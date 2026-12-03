"""CK-resolution tRP in the DRAM state model (CkGrid).

The model counts DFI cycles. At 1:2 a controller can place an ACT on the
later phase of a cycle and meet nRP that the whole-cycle count calls short.
The case is pumice BUG-035 (RTLDesignSherpa): DDR2-300 at a 75 MHz
controller clock, BL4, CL3, RDA on phase 0, ACT on row phase 1.
"""

from __future__ import annotations

import pytest

from CocoTBFramework.components.dfi.dram_state import (
    BankState,
    CkGrid,
    DramStateModel,
    ViolationPolicy,
)
from CocoTBFramework.components.dfi.jedec_timings import timings_from_params

MC_NS = 13.336                       # 75 MHz controller clock
CK_NS = MC_NS / 2                    # DDR2-300 CK at 1:2
PART_NS = dict(tRCD_ns=15.0, tRP_ns=15.0, tRAS_min_ns=45.0, tRC_ns=60.0,
               tWR_ns=15.0, tWTR_ns=7.5, tRTP_ns=7.5, tRRD_ns=10.0,
               tFAW_ns=45.0, tREFI_ns=7800.0, tRFC_ns=127.5)


def _grid() -> CkGrid:
    return CkGrid.ddr2(ck_per_cycle=2, tck_ns=CK_NS, tRP_ns=15.0,
                       tRAS_ns=45.0, tRTP_ns=7.5, tWR_ns=15.0, cl=3, bl=4)


def _model(grid, soft=False) -> DramStateModel:
    t = timings_from_params(tCK_ns=MC_NS, CL=5, CWL=4, BL=4, **PART_NS)
    policy = ViolationPolicy(hard=frozenset()) if soft else None
    return DramStateModel(timings=t, num_banks=8, ck_grid=grid, policy=policy)


def _to(m: DramStateModel, cycle: int) -> None:
    assert cycle >= m.cycle
    while m.cycle < cycle:
        m.tick()


def _rda_at_ck20(m: DramStateModel) -> None:
    """ACT at cycle 0 phase 1, RDA at cycle 10 phase 0 (CK 20, tRAS met):
    the internal precharge starts at CK 22 and the next ACT is legal at
    CK 25 = cycle 12 phase 1."""
    m.on_activate(bank_idx=0, row=0x100, phase=1)
    _to(m, 10)
    m.on_read(bank_idx=0, phase=0)
    m.on_auto_precharge(bank_idx=0, phase=0)
    assert m.banks[0].state == BankState.IDLE


def test_ddr2_grid_derivation():
    g = _grid()
    assert (g.ck_per_cycle, g.nRP, g.nRAS) == (2, 3, 7)
    assert g.rd_to_pre == 0 + 4 // 2 + 2 - 2          # AL + BL/2 + max(RTP,2) - 2
    assert g.wr_to_pre == (3 - 1) + 4 // 2 + 3         # WL + BL/2 + WR
    g8 = CkGrid.ddr2(ck_per_cycle=2, tck_ns=CK_NS, tRP_ns=15.0, tRAS_ns=45.0,
                     tRTP_ns=7.5, tWR_ns=15.0, cl=3, bl=8, al=1)
    assert g8.rd_to_pre == 1 + 4 + 2 - 2
    assert g8.wr_to_pre == (1 + 3 - 1) + 4 + 3


def test_whole_cycle_model_flags_the_legal_act():
    """The limitation the grid exists for: without it the CK 25 ACT is a
    tRP report (precharge at RD + tRTP cycles, then tRP cycles)."""
    m = _model(None, soft=True)
    m.on_activate(bank_idx=0, row=0x100)
    _to(m, 10)
    m.on_read(bank_idx=0)
    m.on_auto_precharge(bank_idx=0)
    _to(m, 12)
    m.on_activate(bank_idx=0, row=0x200)
    assert m.policy.soft_violation_counts.get("tRP") == 1


def test_rda_then_act_at_nrp_passes():
    m = _model(_grid())
    _rda_at_ck20(m)
    assert m.banks[0].last_pre_ck == 22
    _to(m, 12)
    m.on_activate(bank_idx=0, row=0x200, phase=1)     # CK 25: legal
    assert m.banks[0].state == BankState.ACTIVE


def test_rda_then_act_one_ck_short_is_hard():
    m = _model(_grid())
    _rda_at_ck20(m)
    _to(m, 12)
    with pytest.raises(AssertionError, match="tRP"):
        m.on_activate(bank_idx=0, row=0x200, phase=0)  # CK 24: one short


def test_rda_close_waits_for_nras():
    """An RDA right after its ACT: the device holds the precharge to tRAS."""
    m = _model(_grid())
    m.on_activate(bank_idx=0, row=0x100, phase=1)      # CK 1
    _to(m, 2)
    m.on_read(bank_idx=0, phase=0)                     # CK 4 -> own close CK 6
    m.on_auto_precharge(bank_idx=0, phase=0)
    assert m.banks[0].last_pre_ck == 1 + 7             # nRAS bound
    _to(m, 5)                                          # tRC (5 cycles) met
    with pytest.raises(AssertionError, match="tRP"):
        m.on_activate(bank_idx=0, row=0x200, phase=0)  # CK 10 < 8 + 3


def test_wra_close_is_wl_bl2_wr_after_the_column():
    m = _model(_grid(), soft=True)
    m.on_activate(bank_idx=0, row=0x100, phase=1)
    _to(m, 10)
    m.on_write(bank_idx=0, phase=0)                    # CK 20
    m.on_auto_precharge(bank_idx=0, phase=0)
    assert m.banks[0].last_pre_ck == 20 + 7            # CK 27, ACT from CK 30
    _to(m, 14)
    m.on_activate(bank_idx=0, row=0x200, phase=1)      # CK 29: one short
    assert m.policy.soft_violation_counts.get("tRP") == 1
    m2 = _model(_grid(), soft=True)
    m2.on_activate(bank_idx=0, row=0x100, phase=1)
    _to(m2, 10)
    m2.on_write(bank_idx=0, phase=0)
    m2.on_auto_precharge(bank_idx=0, phase=0)
    _to(m2, 15)
    m2.on_activate(bank_idx=0, row=0x200, phase=0)     # CK 30: legal
    assert m2.policy.soft_violation_counts.get("tRP") is None


def test_explicit_pre_is_checked_in_ck():
    m = _model(_grid(), soft=True)
    m.on_activate(bank_idx=0, row=0x100, phase=1)
    _to(m, 10)
    m.on_precharge(bank_idx=0, phase=1)                # CK 21
    _to(m, 12)
    m.on_activate(bank_idx=0, row=0x200, phase=0)      # CK 24: 3, legal
    assert m.policy.soft_violation_counts.get("tRP") is None
    m.on_precharge(bank_idx=1, phase=1)                # idle bank, CK 25
    _to(m, 13)
    m.on_activate(bank_idx=1, row=0x10, phase=1)       # CK 27: 2, short
    assert m.policy.soft_violation_counts.get("tRP") == 1


def test_phase_outside_the_grid_is_rejected():
    m = _model(_grid())
    with pytest.raises(ValueError, match="phase"):
        m.on_activate(bank_idx=0, row=0x100, phase=2)


@pytest.mark.parametrize("bad", [dict(ck_per_cycle=0), dict(nRP=-1)])
def test_grid_rejects_bad_fields(bad):
    base = dict(ck_per_cycle=2, nRP=3, nRAS=7, rd_to_pre=2, wr_to_pre=7)
    base.update(bad)
    with pytest.raises(ValueError):
        CkGrid(**base)
