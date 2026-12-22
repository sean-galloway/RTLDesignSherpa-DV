# Changelog

## [Unreleased]

## [1.3.2] - 2026-12-22

### Fixed

- **A GAXI READY stall that never ends fails the test** (#93).
  `GAXIMaster` takes `stall_fail_cycles` (default 100000, `None` turns it
  off): past it the master raises `AssertionError`, and the transmit
  pipeline no longer swallows it, so the test fails even when it never
  awaits the stalled send. `timeout_cycles` stays a report (since 1.3.0
  VALID is held past it). Every GAXI-based driver gets the bound: the AXI4,
  AXI5, AXI3 and ACE channel drivers (the slave BFMs' R and B drivers
  included), AXIS and AXI-Lite. Set it on a channel
  (`m.aw_channel.stall_fail_cycles`) for a test that holds READY low longer
  on purpose.
- `axis_master` docstrings and docs said a timeout raised cocotb's
  `TestFailure`, which cocotb 2.x removed and which the pipeline swallowed
  anyway.

## [1.3.1] - 2026-12-21

### Fixed

- **ACE `SnoopType` matches IHI0022H.c Table D3-19** (#90).
  `MAKE_INVALID` was `0xC`, a reserved AC encoding; it is `0xD`
  (`0b1101`). A responder decoding the spec value never saw the BFM's
  MakeInvalid, and a DUT driving `0xD` came back as an unknown snoop.
  The enum gains the four AC snoops it lacked: `READ_CLEAN` (`0x2`),
  `READ_NOT_SHARED_DIRTY` (`0x3`), `DVM_COMPLETE` (`0xE`) and
  `DVM_MESSAGE` (`0xF`). The default snoop handler answers ReadClean and
  ReadNotSharedDirty as ReadShared, and both DVM snoops with CRRESP 0 and
  no data, leaving the line untouched; `validate_for_snoop` accepts only
  `0b00000` for DVM Complete and `0b00000` / `0b00010` for DVM Message
  (D13.2.5). Any code that hard-coded `0xC` for MakeInvalid must move to
  `0xD`.
- `components_ace_overview.md`: the responder matrix still showed the
  pre-1.3.0 Modified rows; it now matches the handler.

## [1.3.0] - 2026-12-20

### Added

- **DDR3 ZQ calibration and MRS in the DFI slave PHY** (for the
  RTLDesignSherpa gabbro DDR3 product). `(ras, cas, we) = (1, 1, 0)` now
  decodes as ZQCS, refined to ZQCL when A10 is set (JESD79-3F Table 67); it
  decoded as NOP, so a controller's ZQ commands were invisible. With
  `jedec_timings`, a ZQ issued while any bank is open is reported
  (`ZQ_bank_open`), and any command inside `tZQCS` / `tZQCL` after one is a
  violation. DDR2 / DDR3 MRS now record `mode_regs[BA] = address` and append
  `(cycle, BA, address)` to `mrs_log`, so a test can check the JEDEC init
  order; before, only CA-bus MRW was recorded.
- **CHI monitor knobs for an RTL DUT** (#98): `deactivate_credit_grace`
  on `CHIMonitor` / `create_chi_monitor` (Table B14.2 lets a receiver
  grant "when first entering" DEACTIVATE; a DUT that synchronizes
  LINKACTIVEREQ needs sync depth + 1), the monitor binds and exposes
  `txsactive` / `rxsactive`, every delivered flit carries `direction`
  ('tx' or 'rx' from the monitored node's side), `CHIPort.set_rx_buffer_depth()`
  resizes a BFM's credit pool mid-test, and the binding error says that a
  monitor takes the config of the BFM beside it.
- **CHI BFM family** (#98; `components/chi/`, Arm IHI 0050 Issue H): `CHIConfig`
  with numbered legality rules and the flit widths of Tables B13.6-B13.9;
  every opcode table and field encoding (`chi_opcodes`); one `Packet`
  subclass per channel with bit-exact `pack()`/`unpack()` and aliases for
  the spec's shared bits (`chi_flits`); pure-Python link models (L-Credits,
  FLITPEND one cycle ahead, one LINKACTIVE pair per direction, LCrdReturn,
  a passive `LinkChecker`) in `chi_link`; the request classes, legal
  response sequences, TxnID/DBID pools and Request Retry in
  `chi_transaction`; the B4.1 cache states with the Table B4.38/43/44
  requester and B4.46-50 snoopee transitions, a precise snoop filter and
  the home's completion policy in `chi_cache_model`; and the BFMs
  `CHIRequestNode` (RN-F), `CHIHome` + `CHIHomeNode` (HN-F, memory-backed,
  several ports can share one home), `CHIMonitor` (link + transaction
  checks). Scope: no Resource Planes, replicated channels, DCT, stash,
  atomics, DVM, MTE, RME or C2C; see `docs/components/chi/`. Only the
  `tests/sim/chi` loopback (BFM against BFM through wires) has exercised
  it in simulation; no RTL DUT yet.
- **`Packet.pack()` / `Packet.unpack()`**: an integer packing that honours
  each field's declared `bit_position`. The combined-signal packer in
  `data_strategies` walks `field_names()` from bit 0, which is the reverse
  of the positions `FieldConfig` reports; that path is unchanged (its
  users carry one field) but a spec-fixed layout must use `pack()`.

### Changed

- **CXS and CHI bind through `SignalResolver`** (#97; owner ruling 2026-10-30:
  a family that is not a GAXI composition still uses the shared resolver,
  never a private `prefix + name` binder). The resolver gained a generic
  "flat" config kind (`'flat': True`: plain logical names, no valid/ready
  pair, no mandatory data signal) and the protocol types `cxs` and
  `chi_{rn_f,rn_d,rn_i,hn_f,hn_i,sn_f}_port`, with pattern tables that try
  the spellings a port may use (`crdgnt` / `crd_gnt` / `CXSCRDGNT`,
  `txreqflitv` / `txreq_flitv` / `tx_req_flit_v` / `TXREQFLITV`, a `cxs`
  infix, `prefix` and `bus_name` with or without a trailing underscore).
  Every CXS and CHI constructor and factory takes `bus_name`; `signal_map`
  keeps its keys (logical names) and is now a partial override with typo
  rejection. Existing `prefix='m_cxs_'` style calls bind unchanged. CHI
  lost its `dut_perspective` argument: a DUT names its pins from its own
  side, so a BFM always drives `rx*` and samples `tx*`, and a TB binds a
  CHI port with a prefix and nothing else (the `chi_wires` loopback now
  names each side the way the node across from it would). Both families
  gained `reset_bus()`, the `GAXIMaster` idiom, beside the optional
  `reset=` pin.

### Fixed

- **DFI DRAM model checks tRP in CK at a DFI ratio above 1:1** (an
  RTLDesignSherpa pumice BUG-035 report). `DramStateModel` counts DFI
  cycles, so at 1:2 it placed an RDA's internal precharge tRTP whole cycles
  after the command and asked tRP whole cycles more. It reported a legal ACT
  that a controller put on the later phase of the first legal cycle (an RDA
  at CK 20 with nRP 3, ACT at CK 25). The new optional `ck_grid=CkGrid(...)`
  (`CkGrid.ddr2()` derives the RDA / WRA close per JESD79-2, taking MR0's WR
  when known) records each bank's ACT / RD / WR / PRE in CK and checks the
  precharge-to-ACT window there, for explicit PREs and auto-precharges alike.
  The command handlers take an optional `phase=`, and `DFISlavePHY` passes
  the phase each command sits on. No grid = the whole-cycle model unchanged.
- **`DFISlavePHY` decodes every command in a two-command DFI word** (#99).
  Outside the BL-anchored read model it read only the lowest selected phase,
  so a row command beside a column in the same word (a dual-issue
  controller) was dropped and the slave's bank state diverged. A word with
  two or more selected phases now goes through `decode_all_phases`, as the
  anchored model already did; single-command words are unchanged.
- **ACE default snoop handler answered a Modified line with the wrong
  CRRESP** (#100). `ACEInterface`'s default handler set IsShared on
  CleanInvalid, which leaves the line Invalid (IHI0022 C5: IsShared means
  the snooped master keeps a copy), and never set WasUnique, though a
  Modified line was held unique. Modified now answers ReadShared /
  CleanShared with DT+PD+IS+WU, and ReadOnce / ReadUnique / CleanInvalid
  with DT+PD+WU. Exclusive, Shared and Modified + MakeInvalid are unchanged.
- **`GAXIMaster` holds VALID past `timeout_cycles`** (related to #93). On a
  READY timeout the master cleared VALID and the data bus mid-handshake, and
  the transmit pipeline then moved on to the next beat, leaving the DUT with a
  half-taken transfer (an AXI rule break: VALID may not drop before the
  handshake). `timeout_cycles` is now a report: the master logs once, counts
  the timeout in its stats, keeps VALID and the payload until READY comes,
  and logs again when it does. Liveness belongs to the test's monitors and
  time limit.

- **DFI slave no longer reports a phantom tRTP / tWR on every RDA / WRA.**
  The auto-precharge closed the bank through `on_precharge()` at the
  column's own cycle, which ran the column-to-PRE checks against it.
  `DramStateModel.on_auto_precharge` now records the device's internal
  precharge at the earliest JEDEC-legal instant (tRTP after a read, tWR
  after the last write beat, not before tRAS_min), so the next ACT's tRP is
  checked as after a legal explicit PRE. An auto-precharge on an idle bank
  reports `ap_on_idle_bank`.
- **GAXI slave `stall` policy no longer rescinds a reported handshake.**
  `_recv_phase3` reports a handshake at the falling edge, but the DUT
  clocks it at the next rising edge; switching to `stall` in that gap
  dropped READY out of band, so the BFM recorded a beat the DUT never
  accepted and ran one beat ahead for the rest of the test. While a
  reported handshake is unclocked, the stall now takes effect right after
  the edge.

## [1.2.9] - 2026-10-21

### Fixed

- **AXI slave BFMs walked bursts against AXI A3.4.1.** The AXI3, AXI4 and
  AXI5 slaves stepped INCR beats from the unaligned start address
  (`start + i * bytes`) instead of the size grid (`aligned(start) +
  i * bytes`), advanced FIXED bursts, and placed narrow beats on the
  wrong lanes. Every beat address now comes from one helper,
  `components/shared/axi_burst.py` (`beat_addr`, `beat_lanes`): FIXED
  holds, INCR realigns after the first beat, WRAP wraps in its container.
  Reads come from the beat's bus-aligned window; writes honour the wire
  strobes. Tests that expected an incrementing FIXED read were encoding
  the old behaviour.
- **AXI3 / AXI4 / ACE master strobes on unaligned and narrow beats.** The
  masters now assert no strobes below an unaligned start (A3.4.3) and put
  narrow data on the lanes its address selects.

### Changed

- **`AXI5Master` default AxSIZE is the full bus width** for both reads and
  writes, as the AXI3 / AXI4 masters already did, and beats are placed
  with `beat_lanes`.

## [1.2.8] - 2026-10-18

### Fixed

- **`AXI4SlaveRead(interleave_r=True)` dropped VALID mid-stream.** 1.2.7
  fed the R channel from a coroutine that topped up two beats per clock
  edge. When the transmit pipeline sent the second beat before the
  feeder's next turn, it found the queue empty, dropped VALID and
  restarted a cycle later. The R channel now gets a queue that picks each
  beat round-robin at the moment the channel takes it, and counts every
  waiting beat, so VALID stays up while bursts wait. A burst arriving
  mid-stream joins at the very next beat.

## [1.2.7] - 2026-10-18

### Added

- **`interleave_r=True` on `AXI4SlaveRead`.** The slave read BFM can now
  interleave R beats of different ARIDs, as AXI4 allows. It hands beats to
  the R channel one at a time, at most two queued, round-robin across the
  oldest waiting burst of every ID; a later burst of an ID waits behind
  that ID's earlier one, so per-ID order holds. Default off. Bursts
  interleave only when they wait together, so `response_delay_cycles` is
  the knob that makes them.

## [1.2.6] - 2026-10-18

### Fixed

- **`GAXISlave` dropped a beat after `set_ready_policy('always')`.** The
  call raised READY at once, out of band. If the receive loop was parked in
  its `valid_first` wait, which wakes only on rising edges and does not
  sample, a beat could complete its handshake on the pins and never be
  recorded. One W beat of a write vanished, and the burst landed a beat
  short (an AXI4 -> AXI3 -> AXI4 loopback with overlapping writes, after a
  phase that switched policies). `'always'` now takes effect from the loop
  itself: the `valid_first` wait rechecks the policy every edge and leaves
  for the `'always'` path, raising READY just after a rising edge and
  skipping the randomized delay. `'stall'` still drops READY at once.

## [1.2.5] - 2026-10-18

### Added

- **`pipelined=True` on the AXI3 and AXI5 requesters** (`AXI3MasterRead` /
  `AXI3MasterWrite`, `AXI5MasterRead` / `AXI5MasterWrite`), the same mode
  1.2.4 gave AXI4: each call queues its address, and a write's W beats, onto
  the channel driver without waiting for the transmit pipeline to drain.
  Default `False` is unchanged. Note that with it a write's W beats can
  reach the wire before its AW is accepted, which AXI allows; a DUT that
  requires W after AW needs the default.

## [1.2.4] - 2026-10-17

### Added

- **`pipelined=True` on `AXI4MasterRead` / `AXI4MasterWrite`.** Each call
  queues its address (and, for writes, its W beats) onto the channel driver
  without waiting for the transmit pipeline to drain, so back-to-back calls
  keep VALID high across transactions. Without it a requester drains between
  transactions and cannot saturate a link (0.89 beats/cycle on 16-beat
  writes), which makes it unusable for bandwidth measurement. Default
  `False` keeps the historic drive. Note that each channel driver keeps its
  own READY timeout (`aw_channel` / `w_channel` / `ar_channel
  .timeout_cycles`, default 1000), separate from the call's `timeout_cycles`:
  a DUT that legitimately holds READY low for longer needs both raised.

### Fixed

- **A channel READY timeout dropped the transaction under a misleading
  message.** `GAXIMaster._xmit_phase2` raised `cocotb.result.TestFailure`,
  which cocotb 2.x removed, so the timeout surfaced as an AttributeError and
  the transmit pipeline logged "module 'cocotb' has no attribute 'result'".
  It raises `TimeoutError` with the timeout message now. (The pipeline still
  logs it and moves to the next queued transaction.)
- **The AXI4/AXI5 compliance checkers rejected W before AW.** AXI allows a
  W beat to precede its AW; the checkers flagged it as a violation and
  dropped the beat, so the AW that followed was then mis-paired. Early W
  beats are now held until their AW arrives; any still orphaned at report
  time count as violations (`w_without_aw` in the report).

## [1.2.3] - 2026-10-17

### Added

- **CXS BFM family (`components/cxs`)** -- Credited eXtensible Stream per
  Arm IHI 0079, every published issue (A, B, C, D) and CXS-Lite in one code
  base: `CXSConfig`/`CXSIssue` (per-issue property legality, CXSCNTL layout,
  check widths, RTL parameter map), `CXSCntl` codec with the Table 4-4 / 4.1
  checks, `CXSPacket`/`CXSFlit`, `CXSPacketizer`/`CXSDepacketizer`,
  `CXSTransmitter`, `CXSReceiver`, `CXSMonitor` (credit model, link
  handshake, placement, Odd_Byte_Parity), factories. Not GAXI-based: CXS
  has no READY. Unit tests `test_cxs_config.py` (all 22 rows of Tables
  4-5/4-7) and `test_cxs_packet.py` (Table 4-3 reproduced). Docs under
  `docs/components/cxs/`.

### Fixed

- **Same-ID responses went to whichever call woke first (#94).** The AXI4,
  AXI5, AXI3 and ACE requesters route B / R beats into a per-ID deque, and
  every concurrent `read_transaction` / `write_transaction` on one ID polled
  it; the first to wake took the beats, not the oldest request, so two
  same-ID calls could swap responses while the DUT was correct. Each call now
  takes a ticket where its address is queued (`send()` enqueues
  synchronously, so ticket order is wire order) and consumes beats only at
  the head of its ID's line, which is the AXI ordering rule. The AXI5 atomic
  read-return pickup waits its turn the same way. Shared helper
  `components/shared/id_order.py`; a call that times out or fails (AR / AW
  send, W stream) leaves the line, so it cannot block later calls on its ID. API
  unchanged. Tests: `tests/unit/test_id_order.py` (the swap test fails
  against the old AXI4 and AXI5 code). Found by RTLDesignSherpa
  `test_bridge_2x2_axi5_wakeup[full]` at SEED=80505, which fails on 1.2.2
  and passes with this fix. `axi4_sequence.py` still pops `_response_by_id`
  directly; it orders its own bursts, but do not mix it with concurrent
  `*_transaction` calls on the same ID.

- **CXS framing is per stream.** `CXSDepacketizer` (and so `CXSMonitor` and
  `CXSReceiver`) tracked one open packet per link and flagged legal traffic:
  IHI 0079D 2.5.2 lets flits of different streams (CXSPRCLTYPE / CXSSRCID /
  CXSTGTID) interleave, so each stream now keeps its own open packet; the
  CXSCONTINUOUSDATA insertion rule still applies. `CXSTransmitter`'s
  "never deactivate mid-packet" model is per stream too.
  `CXSConfig.credit_beyond_spec` lifts the 63-credit cap (rule 12 only), for
  a receiver whose buffer is a whole SRAM; it maps to the RTL
  `CXS_CREDIT_BEYOND_SPEC`. 5 new unit tests.

- **Packet field cache served stale masks (#92).** `_FieldCache` keyed every
  entry by `(id(field_config), field_name)` and never validated a hit, so a
  FieldConfig allocated at a freed one's address inherited its masks
  (512-bit data silently masked to 256 bits), and `update_field_width`,
  `remove_field`+`add_field`, a new encoding or a direct FieldDefinition edit
  left the old value cached. Entries now record a weak reference to the
  config, the FieldDefinition object and the attributes the value depends on;
  a hit is served only when all still match. API unchanged. Tests:
  `tests/unit/test_packet_field_cache_staleness.py` (the four bug tests fail
  against the old code; the id-reuse one 20/20).

## [1.2.2] - 2026-10-13

This section was missing when 1.2.2 shipped; reconstructed from
`git log v1.2.1..v1.2.2` at the 1.2.3 release.

### Added

- **AXI3 and APB3 BFM families (#87).** AXI3 mirrors the AXI4/AXI5 layout
  (4-bit len, 2-bit lock, no QoS/REGION, WID on W); the master sets
  WID=AWID and does not interleave, the slave demuxes W by WID. APB3
  subclasses the APB4 BFMs (PSLVERR kept, PPROT/PSTRB rejected and stripped).

### Fixed

- **AMBA spec-conformance signal sets (RTLDesignSherpa#102).** APB5 optional
  signals are the IHI 0024E *CHK set; AXIS5 check signals (IHI 0051B)
  replace TPARITY, and its master/slave/monitor constructors work; AXI5
  uses AxIDUNQ/xIDUNQ in place of `unique`, drops AWTAG/BTAG/RTAGMATCH, and
  BTAGMATCH is 2 bits.
- **ACE snoop encodings per IHI 0022H.c; AXIS5 BFM defects (#89).**
  ARSnoop/AWSnoop enums cover every Table D3-7/D3-8 encoding
  (READ_NOT_SHARED_DIRTY is 0b0011, EVICT 0b100, WRITE_EVICT 0b101), so read
  and write encodings no longer alias. `ACETransactionType` stays as a
  deprecated namespace; a bare value raises TypeError.

## [1.2.1] - 2026-10-06

### Fixed

- **Lifted the `cocotb-coverage<2` dependency cap** — the only change in
  this release. cocotb-coverage 2.0 was validated on cocotb 2.1.0 (RDS
  tooling TASK-029): decorator/class surface unchanged, XML/YML export
  exercised, BKM `val/cdc` coverage run green with the identical artifact
  set as the 1.9.2 control. The 1.2.0 wheel's frozen metadata still
  required `<2`, which blocked any environment from co-installing
  cocotb 2.x + cocotb-coverage 2.0 alongside the framework. No API change;
  pure packaging fix.

## [1.2.0] - 2026-10-06

### Added

- **AXI4-ACE BFM family (`components/ace`)** — full ACE (AXI Coherency
  Extensions) verification components on top of the existing AXI4 BFMs, per
  Arm IHI 0022: `AXI4ACEMaster` / `AXI4ACESlave` (front-side, adds RACK/WACK
  one-cycle auto-pulse after RLAST / B handshake), `AXI4ACESnoopMaster` /
  `AXI4ACESnoopSlave` (AC/CR/CD snoop channels as `GAXIMaster`/`GAXISlave`
  bindings), ACE packets and factories (`ACESnoopPacket`, `ACESnoopResponse`,
  `ACESnoopChannel`, snoop-transaction factories), and a snoop compliance
  checker (`check_cr_order`, `check_cd_order`, `check_crresp_validity`).
  Includes in-package `ACE_QUICKSTART.md`, five docs pages
  (`docs/components/ace/`), and a generated `CocoTB_ACE.pdf` book.
- **`signal_map` support for ACE** — the helper now carries `axi4ace_*`
  interface-naming patterns so ACE BFMs resolve signals the same way the AXI4
  BFMs do.

### Fixed

- **Default snoop handler claimed data transfer on `MAKE_INVALID` of
  MODIFIED/OWNED lines.** The built-in MESI matrix in `ace_interfaces.py`
  returned `data_transfer=True, pass_dirty=True` for MakeInvalid on M/O
  lines, contradicting IHI 0022 and the component's own
  `CRRESP.validate_for_snoop` ("MakeInvalid forbids DataTransfer"). Both
  branches now invalidate without claiming transfer or dirty pass.

### Notes

- Validated against RTLDesignSherpa `val/amba` ACE test grids (13 test files,
  207 parameter combinations at FULL) and the framework unit suite on both
  cocotb 1.9.2 and 2.1.0.

## [1.0.1] - 2026-10-04

### Fixed

- **ACK-mode arbiter monitor: a grant retired by its ACK was never re-armed,
  and ACK was treated as an edge (#50, residual 2).** `_process_ack_mode_grants`
  recognised a new grant only on a rising edge of "this client holds the
  grant", and an ACK only cleared `waiting_for_ack`. An arbiter that
  re-arbitrates on the ACK cycle and grants the SAME client again -- the only
  requester, say -- never lowers `grant_valid` or changes the grant vector, so
  the monitor reported one `new_grant` and tagged every later cycle a
  continuation, while every ACK after the first was `unexpected_ack`. On
  `arbiter_round_robin_simple_ack` that was 5,009 unmatched ACKs in a
  5,002-grant single-requester window, and because the TB counts progress in
  `new_grant` transactions the window ran to its cycle cap instead of its
  grant target. An ACK sampled with the grant it answers now retires that
  grant; whatever is granted on the next sample is a new grant even if the
  vector did not change. The owner's ACK bit is also handed to the compliance
  model as a sampled LEVEL each cycle (the DUT consumes it every cycle, so a
  level held across back-to-back grants acknowledges each of them); stray
  bits from non-owners stay edge-detected so a held stray bit is one event.
  `grant_continuation` is no longer emitted -- a grant that persists after its
  ACK is reported as the new grant it is. Measured on the simple ACK arbiter
  at 4 clients: `unexpected_ack` 176 -> 42, all 42 being stray ACKs the TB
  injects on purpose and now asserts on exactly; the single-requester windows
  land on their grant targets (1000/500) instead of 5,002, and the run takes
  6.8 s instead of 26 s. `arbiter_round_robin[4-1]` is unchanged at 0
  warnings (its Rule 3 drops `grant_valid` for a cycle, which the old code
  handled); `arbiter_round_robin_weighted[4-8-1]` still passes 7/7 scenarios.
  Unit tests in `tests/unit/test_arbiter_monitor_ack_mode.py` (simulator-free
  monitor harness, 7 cases incl. the shapes that already worked).
  `docs/internal/arbiter-ack-mode-compliance.md` updated.

- **Arbiter compliance verdict under-counted past 200 warnings and could
  report real errors as zero.** `_record_warning` kept at most `max_warnings`
  (200) entries in `protocol_warnings` and halved the list on overflow;
  `get_warning_summary` counted from that list. A 16-client run that injected
  789 stray ACKs on purpose got a verdict of 183, and -- since errors share the
  list -- two `round_robin_violation` errors followed by 800 warnings produced
  `total_errors == 0`, the gate every arbiter testbench asserts on, in both
  modes. Totals are now running counters by type and severity that are never
  truncated; the bounded detail list keeps every error entry and discards only
  the oldest warnings. Unit tests in `tests/unit/test_arbiter_compliance.py`.

## [1.0.0] - 2026-10-04

### Added

- **IRQ BFM family (`components/irq`).** `IRQMonitor`, `IRQMonitorGroup`, and
  `IRQPacket` for plain interrupt lines — level or pulse, scalar or vector —
  promoted from RTLDesignSherpa's `bin/TBClasses/irq`, where they lived since
  2026-09-28 so they could be iterated without a package reinstall. A monitor
  samples on a clock edge and decomposes each transition into one packet per
  changed bit; the group drives N lines from ONE sampling coroutine (twelve
  per-edge scheduler wakeups was the difference between 187 s and 359 s on the
  legacy `rlb_top` suite) and provides `expect_only` for the negative
  assertion — naming the line that must NOT have moved. Deliberately not built
  on GAXI: an interrupt line has no handshake, and a line that grows one
  belongs to GAXI instead. Documentation under `docs/components/irq/`;
  unit tests in `tests/unit/test_irq_logic.py`. RDS-side consumers import the
  package from 1.0.0 onward.

- **Partial `signal_map` merges with automatic pattern discovery.** `SignalResolver`'s
  manual mapping was all-or-nothing: omitting any required key raised, so a DUT
  with one oddball port name forced a full hand mapping. A map may now name any
  subset — named keys bind to exactly those DUT signals, omitted keys resolve by
  the normal pattern pass, and a required signal still hard-fails only when
  neither the map nor any pattern finds it. Optional signals are overridable too
  (AXIS single-sig `strb`/`last`/`id`/`dest`/`user`, multi-sig optional field
  names, raw optional logical names). Validation keeps its typo guard (unknown
  keys and names not on the DUT still raise) but no longer demands completeness.
  `signal_mapping_source` reports `manual` / `mixed` / `automatic`. Full maps
  behave exactly as before. Side fix: the full key set from
  `get_axis_signal_map()` (which includes the optional keys) previously tripped
  the unexpected-keys check; it validates now. Unit tests in
  `tests/unit/test_signal_map_partial.py`.

### Fixed

- **cocotb 2.x compatibility (2.1.0 verified over the bridge/math/common/cdc
  BKM coverage set; every fix dual-version).** Three layers, each invisible
  until the one above it was fixed: (1) `cycle_counter()` in the axi4/axil4
  compliance checkers swallowed `CancelledError` through a bare `except:`, which
  cocotb 2.x converts into a teardown RuntimeError — one per armed checker;
  (2) implicit `bool()` on `Logic`/`LogicArray` values now wrapped in explicit
  `int()`; (3) `from cocotb.log import SimLog` and the `cocotb.log` package
  logger are gone in 2.x — SimLog now imports try/except from `cocotb.logging`,
  and the arbiter master's fallback logger uses `logging.getLogger` directly.
  Measured outcome: cdc 349/349, math 401/401, common 945/945 under 2.1.0;
  bridge at exact parity with its 1.9.2 result.

### Changed

- **Docs and shipped READMEs use the positional time unit too.** 50 examples
  across 17 files still showed `Timer(100, units='us')`. The code moved in
  0.6.9 and the documentation did not, so every example was teaching the form
  that raises a DeprecationWarning on cocotb 2.x. Two of those files
  (`components/uart/README.md`, `components/axi4/AXI4_OOO_USAGE.md`) ship
  INSIDE the package, so they reached users in the 0.6.9 wheel.


## [0.6.9] - 2026-10-01

### Changed

- **Signal width is `len(value)`, not `.n_bits`.** `.n_bits` does not exist on
  either cocotb 2.x type. In `ArbiterMonitor` the old probe asked for `binstr`
  and fell back to `.n_bits`; on a 2.x single-bit request signal neither exists,
  so it raised into the handler and silently defaulted to **4 clients**. `len()`
  is the width on every type cocotb returns here -- 1.x `BinaryValue`, 2.x
  `LogicArray`, and 2.x `Logic` (len 1) -- so the whole probe collapses to one
  call that is correct everywhere.

- **The `cocotb-bus<0.3` cap is lifted.** The cap's stated reason was that the
  0.2.x `_add_signal` case-sensitivity asymmetry is "load-bearing in
  apb_components". That was the wrong word: the framework WORKS AROUND the
  asymmetry (`APBSignalMixin._match_optional_case`), it does not depend on it --
  0.2.x gates optional signals on a case-SENSITIVE `hasattr`, so a
  lowercase-port DUT silently loses PSTRB/PPROT/PSLVERR. 0.3.0 fixes that
  upstream, which makes the workaround redundant rather than broken.

  Measured on the APB suite the cap was protecting, cocotb 1.9.2 both sides:
  0.2.1 -> 45 passed, 0.3.0 -> 45 passed. 0.3.0 is additionally REQUIRED for any
  cocotb 2.x work, since 0.2.1 imports the removed `cocotb.decorators`. It
  declares a `scapy` dependency that nothing on our path imports.

- **`Timer`, `Clock` and `get_sim_time` take their unit POSITIONALLY.** 34 sites.
  Not a rename to `unit=`: that keyword does not exist in cocotb 1.9.2 and would
  break the supported version outright (`TypeError: Timer.__init__() got an
  unexpected keyword argument`). Measured across both versions, positional is the
  only form that is clean on BOTH -- `units=` still works everywhere but raises a
  DeprecationWarning on 2.x, and one area's run emitted 1884 of them. Our own
  `TBBase.start_clock(units=...)` keeps its keyword; it is not a cocotb API.

- **Signal values are read with `int()` and `str()`, not `.integer` and
  `.binstr`.** 80 sites across 14 modules. This is forward compatibility with
  cocotb 2.x and it is not cosmetic: in 2.x a MULTI-bit signal returns a
  `LogicArray`, which still has `.integer` (deprecated), but a SINGLE-bit signal
  returns a `Logic`, which has **no `.integer` at all**. So every
  `valid.value.integer` style read -- handshakes, ready/valid, enables -- raises
  `AttributeError` under cocotb 2.x while the wide reads keep working, which is
  the most confusing possible failure distribution.

  `int()` is correct on every type cocotb has returned here: 1.x `BinaryValue`,
  2.x `Logic` and `LogicArray`. Verified equal to the old accessor on 1.9.2
  before the change (`int(b) == b.integer` and `str(b) == b.binstr` across
  several widths), so behaviour on the supported version is unchanged.

  `.is_resolvable` is untouched -- it exists on both 2.x types, so the 54 uses of
  it needed no change.

  Four unit-test doubles gained `__int__`/`__str__`. They modelled `.integer`
  only, which is a type cocotb 2.x does not have; a double that cannot represent
  the real object makes the code reading it untestable against the version it
  must run on.

- **The package version has ONE source.** `pyproject.toml` now declares
  `dynamic = ["version"]` and reads `CocoTBFramework.__version__`, so
  `pip show` and the module can no longer disagree. They had disagreed for six
  releases: the published 0.6.7 wheel shipped `__version__ = "0.6.1"` while its
  own METADATA said 0.6.7, so anything checking the module's version after an
  upgrade -- the natural way to confirm a reinstall took -- got an answer three
  releases stale. Guarded by five tests in `tests/unit`.

- **CI runs the unit tests.** The workflow was `ruff`, an import check and
  `python -m build`, with no pytest step at all despite 1509 tests in the repo.
  A `unit-tests` job now runs them, which is what makes the version guard above
  more than decoration.

- **The `[sim]` extra requires `cocotb-test>=0.3.0`, so a plain install cannot
  break a consumer's tree.** `cocotb-test` 0.2.5 imports `cocotb.config`, which
  cocotb 2.x removed, and cocotb 2.1.0 is live on PyPI -- so any
  dependency-resolving install of this package was free to pull cocotb 2.x and
  make every `cocotb_test`-based test in a consuming repo fail at collection with
  `ModuleNotFoundError: No module named 'cocotb.config'`. The error names the
  test file and never mentions cocotb-test, so it reads as a broken repo rather
  than a dependency conflict; it took out a consumer's whole tree on 2026-09-30.
  - The fix is **requiring the fixed cocotb-test, not capping cocotb**. 0.3.0
    (2026-09-23) carries no `cocotb.config` reference at all -- it uses
    `cocotb_test.compat` (`cocotb_2x_or_newer`, `cocotb_config`) -- declares only
    `cocotb>=1.5`, and the shim works on cocotb 1.x as well. So the conflict is
    gone at the source instead of constrained around, and consumers remain free
    to pair this framework with cocotb 2 and cocotb's own native runner.
  - An earlier draft of this change capped `cocotb>=1.9.0,<2` in the extra
    instead. That worked, but it was a workaround for an already-fixed upstream
    bug and it needlessly pinned cocotb-test 0.3.0 users to cocotb 1.x, so it was
    replaced before release.
  - The **core** `cocotb>=1.9.0` floor stays open and uncapped.
  - `cocotb-bus` is capped `<0.3` and `cocotb-coverage` `<2`: those two ARE core
    imports, written against 0.2.x bus behaviour (the `_add_signal`
    case-sensitivity asymmetry on optional signals is load-bearing in
    `apb_components`) and against coverage 1.x, and both have untested newer
    majors on PyPI.

## [0.6.8] - 2026-09-30

### Added

- **Arbiter round-robin scoring and burst detection are real.**
  `ArbiterCompliance.analyze_round_robin_compliance()` returned a hardcoded
  `rr_efficiency` of 1.0 whatever the grant sequence did, and
  `detect_burst_behavior()` a hardcoded `bursts_detected` of 0 -- so a
  round-robin arbiter that starved half its clients passed its own testbench.
  Both compute from the observed grants now. Adds shared-catalogue and
  saturating request profiles.

- **AXI5 chunked reads can arrive out of order** (#81). `AXI5SlaveRead` gains
  `chunk_order` (`in_order` default, `reverse`, `random` seeded by
  `chunk_seed`). `RCHUNKSTRB` is every chunk of the beat rather than a constant
  0, `RCHUNKNUM` the beat's first 128-bit chunk, and `RLAST` lands on the final
  transfer whichever beat that is. Chunk-width and tag-width checks added.

- **AXI5 slave BFMs keep a real tag store.** Memory Tagging was a stub:
  `BTAGMATCH` returned 1 for any non-zero `AWTAGOP`, `RTAG` was always 0, and no
  tag was ever stored. Adds `axi5_tag_store(memory_model)` -- a 16-byte granule
  to 4-bit tag mapping -- plus per-beat `WTAG` / `WTAGUPDATE`.

- **AXI5 read-return atomics end to end.** `AXI5SlaveWrite` performs
  AtomicStore/Load (ADD CLR EOR SET SMAX SMIN UMAX UMIN, both endiannesses),
  AtomicSwap and AtomicCompare against its memory model instead of writing the
  operand as a plain write, and hands the location's original data to the paired
  `AXI5SlaveRead` through the new `send_read_return()` and read-return channel.
  The compliance checker knows about them.

- **`APBMaster.write` / `APBMaster.read` single-transfer helpers.** The APB4
  master had none; only `APB5Master` did, so dispatching an APB4 master port
  through `master_apb[i].read/write` raised `AttributeError`.

- **WB4 classic (B4 standard) mode** on the master, slave and monitor.
  `classic=True` holds the request on STB/CYC until termination, one
  outstanding, STALL ignored.

- **`WB4Slave.base_addr` and an out-of-range ERR contract**, subtracted the way
  `AXI4Slave*.base_addr` is. A bounds miss now terminates ERR instead of raising
  inside the sampling loop and killing the BFM. Adds `WB4Master.write` / `read`.

- **Optional JEDEC spacing audit on the DFI wire** (`DFISlavePHY`). A controller
  enforces command spacing upstream, but what reaches the DRAM is what matters
  and the two can differ: the motivating case had an arbiter-side history
  checker reporting zero tRFC violations through an entire failure while the
  wire was violating tRFC by 12 cycles.

- **Both Lite families reach full module parity with axi4/axi5.** `axil4` and
  `axil5` now carry compliance_checker, packet, packet_utils, transaction,
  timing_config, randomization_config and randomization_manager; the set was
  previously missing from one or both.

- **Timing profiles for both Lite families**, plus a real package surface. The
  Lite modules follow AXI5 rather than AXI4, deliberately.

- **Every AMBA family carries all seven canonical timing profiles** -- fixed,
  constrained, fast, backtoback, burst_pause, slow_producer, high_throughput.
  All four AXI families were missing five of them.

- **The Lite families get their own signal-mapping protocol entries.** The
  per-protocol mechanism was intact and simply unused for AXI4-Lite and
  AXI5-Lite: those channels were built from `GAXIMaster`/`GAXISlave` and took
  those components' default `protocol_type`, so every Lite channel resolved as
  `gaxi_master` / `gaxi_slave`.

- **`GAXISlave.ready_policy`** (`valid_first` | `always` | `stall`). The slave
  modelled only one consumer -- wait for valid, then apply `ready_delay` -- and
  because that wait is a clocked loop, ready landed a cycle after valid even at
  `ready_delay=0`.

- **SMBus slave clock stretching actually stretches.** `clock_stretch_cycles`
  was accepted and stored but never used; the slave now holds SCL low for
  `clock_stretch_cycles * clock_period_ns` before each ACK it sends, so a DUT
  master's SCL-hold and timeout paths can be exercised at the bus level.
  Default 0 keeps the previous behaviour.

### Changed

- **AW issuance is decoupled from the W critical section** (axi4 and axi5). The
  master-write interfaces held one lock across "send AW, send all W beats",
  which is stricter than AXI requires and capped the master at roughly one write
  outstanding. AXI explicitly permits AW0, AW1, then W0, W1.

- **The GAXI per-cycle path does less work.** `get_sim_time('ns')` was taken
  unconditionally in six phase functions (three each in `gaxi_master` and
  `gaxi_slave`) whose every reader is debug-only. Profiling a pumice scheduler
  run showed these as the largest non-scheduler cost.

### Fixed

- **AXI4 out-of-order slave write pairs W beats with the oldest AW, not the
  lowest pending ID.** AXI4 write data carries no ID, so a Subordinate pairs W
  beats with AWs by arrival order -- "out of order" in this BFM means B
  responses complete in a different order, never that data arrives in one.
  `AXI4SlaveWrite`'s OOO path handed the next W beat to the lowest pending
  transaction ID still needing data, which is a different transaction whenever a
  later AW carries a lower ID.

- **`DFISlavePHY._byte_addr` scales by the DEVICE word, not the DFI phase.** A
  DRAM column addresses one device word, so the scale is `device_bytes`;
  `bytes_per_beat` is one DFI phase's data slice, a different quantity. They are
  equal in the default single-granularity setup, which is why this survived.

- **APB optional signals bind case-insensitively**, like the required ones.
  `cocotb_bus` is asymmetric and silently so: required signals go through
  `_add_signal(..., case_insensitive)` while optional ones are gated on a bare
  case-sensitive `hasattr`, with the miss logged at DEBUG.

- **The twenty Lite identifiers are registered in `protocol_types`**, and the
  two registries are pinned against each other. `protocol_types` validates
  `protocol_type` at construction while `signal_mapping_helper` resolves it to
  patterns; a name added to one and not the other is a silent gap.

- **AXIL optional fields were unsettable, and EXOKAY was treated as an error.**
  Three defects in the shared transaction methods, none visible to a static
  test. All are in `axil4_interfaces`, so AXIL4 carried them too.

- **GAXI `ready_policy` branches take the shared `FallingEdge`.** The `always`
  and `stall` branches returned early from `_recv_phase2`, skipping the edge
  that places phase 3's sampling mid-cycle where valid/ready are stable. Phase 3
  then sampled at the wrong point and silently missed handshakes.

- **The `always` ready policy awaits valid before capture.** The first cut
  returned immediately after asserting ready, skipping the wait entirely, so
  phase 3 sampled before the producer had driven anything and the packet was
  lost -- 12 cycles of valid && ready on the pins with `recvQ` still 0.

- **The SMBus monitor creates fresh edge triggers on every wait iteration.**
  Reusing the `RisingEdge`/`FallingEdge` triggers across `First()` calls hung
  `_wait_scl_edge_or_condition` whenever SDA moved twice while SCL was low.

- **A wavedrom static qualifier no longer consumes a sequence cycle.**
  `TemporalRelation.SEQUENCE` forced strictly increasing cycles between every
  pair of consecutive events, including `SignalStatic` ones -- but a static is a
  level qualifier with no edge to place, so advancing the counter silently
  inflated a sequence's minimum length.

- **`AXI4SlaveRead` lane-positions narrow reads.** A read with ARSIZE below
  the bus width came back with its bytes in the low lanes whatever the
  address, while the write path already placed narrow W data in the
  addressed lanes. A master that lane-selects correctly (rapids
  `ctrlrd_engine` reading 32-bit words on a 64-bit bus) therefore saw zeros
  at every address with lane bits set, and its testbench had to keep a
  hand-rolled R driver just to place the word -- the one thing the
  framework slave was supposed to replace. `_generate_read_response` now
  shifts the memory bytes to `addr % bus_bytes` when `bytes_per_beat` is
  below the bus width; full-width reads and the no-memory pattern path are
  unchanged. Consumers that issue narrow reads and expected the low-lane
  form (the dwidth-converter read tests were re-checked) see the bytes
  where the bus actually carries them.

- **`SMBusMaster` now sees a clock stretch.** Every SCL high phase released
  the line and then waited a fixed delay, never checking that the wire went
  high, so a target holding SCL down was clocked straight through: the delay
  expired, the master pulled SCL low again, and a high phase the target never
  saw had been and gone. In `_receive_bit` that meant SDA was sampled before
  the target had presented the bit, so a stretched read returned whatever
  happened to be on the wire with no error reported. All five release sites
  (START, repeated START, STOP, `_send_bit`, `_receive_bit`) now go through
  `_scl_high_phase`, which waits for `scl_i` to actually read high before the
  phase is counted. The wait is bounded by `stretch_timeout_ns` so a target
  that never releases fails the test instead of hanging it; `stretch_events`
  and `stretch_timeouts` count what happened. `SMBusSlave` was never affected
  -- it is edge-driven off the real wire. Clock stretching is the feature a
  target engine exists to exercise, so this BFM could not test target mode at
  all (issue #79; found bringing up SMBus target mode in RTLDesignSherpa,
  RLB-011).

### Added

- **The Wishbone B4 BFMs carry the `CTI`/`BTE` burst hints.** `WB4Packet`
  gains `cti` and `bte`; `WB4Master` drives them, and `WB4Slave` and
  `WB4Monitor` sample them off the wires onto the packet they build. Both
  wires are optional on the port: a bus without them reads CLASSIC/LINEAR,
  which is exactly what a bus that HAS them and ties them off carries, so a
  test never branches on which kind of bus it is on and `has_burst_hints`
  says which it got. The monitor treats a hint as part of the request, so a
  master that changes `CTI` under a stalled `STB` is reported as
  `request_changed` like any other changed field, and `monitor.bursts`
  counts accepted transfers by `CTI`. No BFM acts on a hint -- they are
  advisory in B4 chapter 4 and what a burst means belongs to the peripheral.

  Until now the hints existed in the RTL library (behind `USE_BURST_HINTS`)
  but were invisible to the framework, so the only test that could see them
  was a loopback where both ends were the DUT. A standalone master or slave
  test had nothing to assert against (issue #80; RTLDesignSherpa TASK-088).

- **`WB4Sequence.assign_burst_hints()` / `clear_burst_hints()`.** Lays a
  plausible registered-feedback pattern over a built sequence: runs of
  `INCR` closed by one `EOB`, one `BTE` held for the length of each run,
  classic transfers between. A burst that would run off the end is closed on
  the last transfer, so a sequence never ends mid-burst. `clear` puts every
  transfer back to CLASSIC/LINEAR, which is what a DUT built without the
  hints must show whatever it was handed -- the pair is how a test checks a
  `USE_BURST_HINTS` parameter in both directions. `stats` gains
  `burst_transfers` and `burst_ends`.


- **`SMBusMaster.write_raw` / `read_raw`.** START, the address, a byte
  stream, STOP -- with no command byte, no repeated START and no length,
  which is what a target under test usually needs. `write_raw` reports the
  ACK for every byte rather than only the address, because a target NAKing
  its third byte because its FIFO filled is exactly the behaviour worth
  checking.

### Changed

- **One out-of-range contract for every memory-backed slave BFM.** An access
  beyond the slave's `MemoryModel` answers `SLVERR` (`PSLVERR` on APB) with
  nothing written and `0xDEADDEAD…` read data, logged once as a WARNING, on
  `AXI4/AXI5/AXIL4/AXIL5 Slave{Read,Write}` and `APB/APB5 Slave`. Previously
  AXI4/AXI5 answered OKAY, dropped the write and returned the address as
  data, AXIL answered SLVERR, and APB grew its memory -- so the same probe
  got different answers from different slave types (RTLDesignSherpa
  BRIDGE-008). New: `MemoryModel.in_range`, `MemoryModel.oor_warning`,
  `oor_read_data`, `OOR_READ_PATTERN`. AXI write bursts are checked whole
  before anything lands. **Behaviour change:** `APBSlave` / `APB5Slave` /
  `create_apb5_slave` now default `error_overflow=True`; pass `False` to keep
  auto-expansion.
- **`AXI4MasterWrite` / `AXI5MasterWrite` keep the response code on an
  error B.** `write_transaction` returned `response=None` for a SLVERR/DECERR
  (it raised internally and fell into the timeout handler), leaving only the
  error string to parse. It now returns `success=False`, `error`, and the
  actual `response` (plus id/trace on AXI5). Timeouts still return
  `response=None`.
- **`AXI4ComplianceChecker` / `AXI5ComplianceChecker` actually bind, or
  raise.** Their channel monitors were built without a `protocol_type`, so
  every sideband field was required; on any real port setup failed, the
  checker logged a warning, disabled itself, and `get_compliance_report()`
  answered `compliance_checking: disabled` -- which every caller reading
  "zero violations" passed on. Monitors now use the same per-channel
  `protocol_type` as the BFMs (optional-field set included), and a setup
  failure raises `RuntimeError`. A checker that reports `disabled` should be
  treated as a failed test by its caller.
- **Compliance checkers resolve the port prefix's separator, and say whether
  they are armed.** `_has_channel_signals` concatenated the prefix naively,
  so a port written `cpu_m_axi` rather than `cpu_rd_axi_` resolved no
  channels: no monitors were built, `monitors_active` stayed False, and the
  report still said `compliance_checking: enabled` with zero violations.
  Armed-and-blind reads exactly like clean. The prefix is now resolved once
  against both spellings, a checker that binds nothing logs a WARNING, and
  `get_compliance_report()` carries `armed` and `channels` so a caller can
  refuse a verdict with nothing behind it.

### Added

- **Wishbone B4 sequences** (`components.wb4.wb4_sequence`): `WB4Sequence` and
  `WB4Transaction`, the traffic axis for wb4. A builder in the `AXI4Sequence`
  style rather than the older parallel-list shape, and smaller than either
  because B4 has no bursts, no protection bits, and the termination status is
  the slave's answer rather than stimulus. Primitives `add_write` /
  `add_read`; patterns `add_block`, `add_readback_pairs`,
  `add_strobed_writes`, `add_random_workload`; shaping `filter`, `shuffle`,
  `reset`; output `to_packets(master=None)` (which raises on a width mismatch
  against the BFM) and `stats`. The Wishbone-specific part is `windows`:
  `(lo, hi, probability)` triples that steer a fraction of a random workload
  at the address ranges a device under test decodes as ERR or RTY, tagging
  each transfer with the window it came from. Every hand-written wb4
  testbench in the main repo had grown its own copy of that address picking.
  Seeded sequences are reproducible and own their generator, so building one
  never perturbs the global RNG. 22 unit tests.

- **Wishbone B4 components** (`CocoTBFramework.components.wb4`): `WB4Master`,
  `WB4Slave`, `WB4Monitor`, `WB4Packet`, factories, and the shared constants
  in `components/shared/wb4_common.py`. B4 PIPELINED mode: STB under a CYC
  envelope with STALL as an inverted ready, one of ACK/ERR/RTY per clock
  terminating accepted requests in order. Not a GAXI composition -- STALL may
  assert with nothing pending, CYC spans the cycle, the termination has no
  ready and pairs with the oldest request -- so the family follows the APB
  shape (own driver, responder, monitor on `cocotb_bus`) and reuses every
  shared part: `FlexRandomizer` timing, `MemoryModel`, `Packet`/`FieldConfig`.
  The slave answers from a memory model with a per-request `status_hook`;
  the master bounds requests in flight and can `abort()` (drop CYC with
  requests outstanding) with `hold()`/`resume()` so a test can reconcile its
  bookkeeping; the monitor counts protocol violations and the peak in-flight
  count, which is how a test proves pipelining actually happened. Data
  signals bind as `DAT_W`/`DAT_O` and `DAT_R`/`DAT_I`; ERR and RTY are
  optional. `classic=True` on all three selects B4 standard mode (request
  held until terminated, no STALL, one outstanding; the slave and monitor
  take a held presentation once and never in the clock its termination is
  driven). Driven by the main repo's `wb4_master`/`wb4_slave` RTL, in both
  modes, and their three `val/amba` tests. There is no Wishbone B5.

## [0.6.7] - 2026-08-27

### Added

- **AXI5-Lite components** (`CocoTBFramework.components.axil5`) ([#76]).
  AXI5-Lite is AXI4-Lite plus optional signal groups: it changes no
  channel's handshake, ordering or response semantics, so the four
  interfaces subclass the AXIL4 ones and swap in an AXI5-Lite
  field-config helper rather than forking ~950 lines of identical channel
  logic. 753 lines including tests, against the ~3400 a copy of `axil4`
  would have been.

  That is deliberate rather than an optimisation. `axi5` was built as a
  standalone duplicate of `axi4`, and a second implementation of one
  protocol with nothing comparing the two is how they drift. Here the
  comparison is executable: `test_axil5_with_no_features_is_axil4`
  asserts that with every switch off the two produce field-for-field
  identical configs, which is what makes "AXIL5 is AXIL4 plus options"
  true rather than aspirational — and what lets an AXIL5 BFM drive an
  AXI4-Lite DUT.

  Optional groups, each off by default and each defaulting to 0 so they
  are all legal `optional_fields` entries under the zero-default rule
  from [#75]: USER, TRACE, LOOP, MPAM, MECID, NSAID, POISON (width
  derived from the data width) and exclusive access. Deliberately not
  modelled: bursts, cache/QoS attributes, atomics, memory tagging,
  read-data chunking and coherency — AXI5-full features a single-beat
  Lite interface does not carry, and offering them would let a testbench
  drive traffic no AXI5-Lite DUT can legally see.

  Functional coverage lives in the RDS consumer
  (`val/amba/test_axil5_master_rd.py`), which drives the existing
  `axil4_master_rd` RTL with AXI5-Lite BFMs — real construction, real
  signal resolution, real read data checked against a memory model. The
  optional groups themselves have no functional test: that needs RTL with
  those ports, and no AXI5-Lite DUT exists yet.

### Fixed

- **AXIL5 factories returned a subset of the AXI4-Lite contract**
  ([#76]). The first, hand-written `axil5_factories` dropped `write`,
  `read`, `read_reg`, `write_reg`, `simple_read`, `simple_write` and both
  compliance checkers from `create_axil5_master`; the slave also dropped
  `memory_model`; and `create_axil5_system`,
  `create_simple_axil5_master` and `create_simple_axil5_slave` did not
  exist. The returned dictionary *is* the factory API — callers index it
  by key — so every omission was a `KeyError` in user code rather than an
  error in the framework, and all 29 axil5 tests passed anyway because
  nothing compared the two contracts.

  The contract now has one definition: `axil4_factories` grows six
  `build_*_components()` helpers holding the return-dict construction,
  and both protocols' factories call them. The protocol-agnostic
  compliance helpers are re-exported rather than copied.

- **CI lint break from 0.6.6.** `AXIL4_DEFAULT_OPTIONAL_FIELDS` was
  inserted between the imports, pushing four below module-level code
  (E402). Moved below the import block. The published 0.6.6 wheel is
  unaffected — E402 is style-only and every build-and-verify job passed.

### Changed

- **`AXIL4` gains two extension points**, both behaviour-preserving: the
  `FIELD_CONFIG_HELPER` class attribute with a
  `_build_field_config_options()` hook (all ten channel constructions now
  route through them; the base hook returns `{}`), and the factory
  return-dict builders above. A guard asserts no call site bypasses the
  field-config hook — one left pointing at the concrete helper would pass
  every AXI4-Lite test while silently handing an AXIL5 component an
  AXI4-Lite channel, leaving the DUT's optional signals undriven and
  unchecked.

[#76]: https://github.com/sean-galloway/RTLDesignSherpa-DV/issues/76

## [0.6.6] - 2026-08-27

### Fixed

- **`optional_fields` was read but never populated, so every AMBA
  qualifier became mandatory** ([#75]). 0.6.5 shipped the fatal binding
  rule (a declared field that binds to nothing is a broken testbench,
  not a warning) whose resolver reads a config-level escape list —
  `self.config.get('optional_fields', ())` — that no entry in
  `PROTOCOL_SIGNAL_CONFIGS` ever defined. The per-instance
  `optional_fields=` kwarg that unions with it did not ship until this
  release, so 0.6.5 carries the fatal rule with no escape hatch of
  either kind: `AxUSER`, `AxREGION`, `AxQOS`, `AxLOCK`, `AxCACHE` and
  `AxPROT` are mandatory on every DUT, and any DUT omitting one dies at
  construction. Consumers on 0.6.5 should upgrade — in RDS this broke
  every `val/amba` AXI4/AXIL4 test, and 12 of 32 AXI4 modules there omit
  `ARREGION` alone.

  The tier is now populated through named constants
  (`AXI4_OPTIONAL_AX_FIELDS`, `AXI5_OPTIONAL_AR_FIELDS`, …) rather than
  20 inline tuples. AXI-Lite has no per-channel protocol config — its
  channels ride the generic `gaxi_*` ones — so its tier is
  `AXIL4_DEFAULT_OPTIONAL_FIELDS`, unioned rather than replaced by the
  four AXIL4 interface classes.

  The rule deciding what may go in these sets is now stated once, above
  `PROTOCOL_SIGNAL_CONFIGS`: an unbound field reads 0 forever, so a
  field may be optional **only if** the protocol default for the omitted
  signal is also 0. Where the two agree, an absent port and a port tied
  to its default are indistinguishable. Where they disagree, silent-0
  produces a different, *legal*, wrong transaction rather than a missing
  one — `AxSIZE` defaults to the full bus width (0 means 1 byte per
  beat), `AxBURST` to INCR (0 means FIXED), `WSTRB` to all lanes (0
  writes nothing), `xLAST` to 1 (0 never ends the burst). Those four
  stay required however optional they look. `xID`, `AxLEN` and `xRESP`
  do default to 0 and the rule would permit them; they are excluded
  anyway, because an ID that silently reads 0 collapses ID-reordering
  traffic into single-ID traffic and still passes.

  Guarded by `tests/unit/test_signal_mapping_optional_fields.py` —
  static table checks, no DUT or simulator — and mutation-checked six
  ways. Its stale-name check earned itself immediately: the AXI5 address
  channels are not symmetric (atomics and write tagging are AW-only,
  read-data chunking AR-only) and one shared tuple had put each on the
  wrong channel.

- **AXI4/AXIL4 BFM width defects: fixed-size-2 defaults, dropped narrow
  writes, list-data crash** ([#71]). Three defects that coincide on a
  32-bit bus and diverge on any wider one. `AXI4MasterWrite`/`Read`
  defaulted `AWSIZE`/`ARSIZE` to 2 (4 bytes) while defaulting `WSTRB` to
  all lanes of the full bus — an AXI violation above 32 bits, so slaves
  legally mis-sliced or dropped the write. Defaults are now the full bus
  width, and an explicitly narrow size gets lane-correct per-beat
  strobes with lane-positioned data. `AXI4SlaveWrite` sliced W data to
  `1 << AWSIZE` bytes but kept the bus-width strobe, so
  `memory_model.write` rejected the mismatch and the write vanished; it
  now writes the full bus word at the bus-aligned address with the wire
  strobe, handling narrow and full beats identically.
  `AXIL4MasterWrite.write_transaction` crashed formatting a debug log
  when handed the AXI4 API's `[data]` list shape, and now accepts either.

### Added

- **Per-instance `optional_fields` opt-out** ([#73]). AMBA5 removed
  `AxREGION`, so an AXI4-shaped BFM bound against an AXI5 port died
  fatally on a port that cannot exist. `SignalResolver` takes
  `optional_fields`, unioned with the protocol config's own set; the
  GAXI bases plumb it through (stripping it before cocotb via
  `FRAMEWORK_KWARGS`) and the AXI4/AXI5/AXIL4 interfaces forward it to
  every channel. Pass nothing and binding stays exactly as fatal.

- **`resp_override` on `AXI4SlaveRead`**, matching the AXIL4
  convention. The AXI4 read slave hardcoded `resp=0` on every beat, so a
  DUT's R-path error handling was untestable — the gap that blocked
  reproducing a converter response-folding defect where `SLVERR|EXOKAY`
  inflated to `DECERR`. Takes a callable `(address) -> resp code`, or
  `None` to leave the natural response alone. Per-address, so a test can
  fail exactly one sub-beat of a wide beat, which is what distinguishes
  a severity-fold bug from blanket error propagation.

- **LPDDR2 per-bank refresh (`REFpb`) in the DRAM state model**. JESD209-2
  §6.6 semantics: the refreshed bank is chosen by the device's internal
  rotor, so the command carries no bank address and the controller can
  only track the sequence. `DramStateModel.on_refresh_bank()` requires
  the rotor bank to be precharged, refreshes it alone for `tRFCpb`
  (falling back to `tRFCab` when the timing set has no per-bank value),
  and leaves every other bank accessible — `_check_not_refreshing` is
  bank-aware, so demand to other banks during a `REFpb` window no longer
  false-flags while the `REFab` window still blocks everything.
  `refpb_rotor` / `refpb_total` are exposed for test observability.

### Changed

- **Bridge concurrency suite green 8/8** ([#72]), after three masking
  layers were removed (converter-update compile breakage, default-fatal
  style lint, and the BFM width defects above). Unmasked, it caught real
  generator defects, fixed and regenerated in RDS — most seriously that
  xbar request channels were bare OR-merges with no arbiter, so two
  masters targeting one slave in the same cycle merged field-by-field
  and both saw the ORed ready. Now per-slave round-robin arbitration
  with grant locked until handshake.

- **Bridge suite drives wide-unaligned upsize traffic end-to-end**
  ([#74]). Mid-wide-word burst starts are supported, AXI-correct
  behavior (addressed-lane data with byte enables), and the suite is the
  end-to-end coverage for it. Doing so caught a real race: the write
  converter's AW-lane queue popped on the wide side's `WLAST`, so a
  back-to-back burst's first narrow beat could sample the previous
  burst's stale lane.

[#71]: https://github.com/sean-galloway/RTLDesignSherpa-DV/issues/71
[#72]: https://github.com/sean-galloway/RTLDesignSherpa-DV/issues/72
[#73]: https://github.com/sean-galloway/RTLDesignSherpa-DV/issues/73
[#74]: https://github.com/sean-galloway/RTLDesignSherpa-DV/issues/74
[#75]: https://github.com/sean-galloway/RTLDesignSherpa-DV/issues/75

## [0.6.5] - 2026-08-24

### Added

- **Consumer-supplied JEDEC timing profiles** ([#67]). `DFIBase` takes
  `timings=` as a mandatory argument, and profiles are vendored only
  where a public JEDEC speed bin fixes the numbers — which HBM4 never
  will, since JESD270-4A leaves the AC table vendor-defined, and which
  DDR5/LPDDR5/LPDDR6 do not have yet. The practical effect was that
  those devices could not be constructed at all: their CA maps decoded
  correctly in unit tests while a consumer never got far enough to use
  them. Two supported ways to close that gap:

  - `timings_from_params(tCK_ns=..., tRCD_ns=..., tWTR_ck=..., ...)`
    builds a profile in code from datasheet values. Every timing takes
    an explicit `_ns` or `_ck` suffix — the two differ by roughly an
    order of magnitude, so an ambiguous value is rejected rather than
    guessed at and silently mis-timing every command.
  - `write_timings_template(path, device=...)` emits a CSV skeleton
    carrying every required parameter with the value column empty, for
    keeping timings in a file. It ships no default values on purpose: a
    template with plausible numbers in it is a profile nobody remembers
    to edit.

  Both route through the same conversion as a vendored CSV — identical
  ceiling rounding, `extras` preserved — verified by round-tripping a
  vendored profile through the in-code API and asserting equality.
  `available_timings()` lists what is vendored, and an unknown name now
  reports both that list and the way out instead of a bare
  `FileNotFoundError` on a path.

- **DFI slave command logging carries the decoded CA fields**. The
  slave's `DFI_CMD_TRACE` output logged only the folded `(bank, addr)`
  pair, discarding every selector the CA decode had just recovered —
  pseudo-channel, sub-channel, stack ID, auto-precharge — which are the
  first things wanted when a burst lands somewhere unexpected. Lines now
  follow the AXI BFM shape (sim timestamp, component, then every field
  that decided what the slave did) and the timestamp helper degrades
  gracefully outside a simulation rather than letting a logging call
  raise.

- **`log=` on the DFI slave, monitor and master**. All three pinned
  `self.log` to the cocotb entity logger unconditionally, so their
  output went somewhere other than the log file holding the transactions
  that caused it. They now take an injectable logger the way the AXI
  BFMs do, defaulting to the entity logger when none is given, so a
  testbench can hand them its TBBase logger.

### Fixed

- **`DFISlavePHY` no longer asserts `dfi_init_complete` at
  construction** ([#70]). The 0.6.3 spec-verification sweep added it
  to the constructor's idle drives, but readiness is a protocol EVENT,
  not a tie-off: it releases any DUT init FSM waiting in its dfi-init
  state, and a testbench that owns the bring-up choreography (hold low
  through reset, assert N cycles later — the pumice TBs say in as many
  words "inputs that the BFM does NOT drive") got stomped. On pumice
  the stomp launched the LPDDR2 MR walk early enough to scramble its
  CA framing — MRW writes to MR{63,10,1,2,3} decoded as MR{0,5,4,3}
  with wrong data. Bisected to the sweep commit itself with a
  missing-signal shim so every commit in the range was constructable,
  and pinned by a clean-build A/B (0.6.2 passes, 0.6.4 fails,
  identical decode source). The constructor's other status drives are
  genuine idles (requests to 0) and stay. Tests that want the BFM to
  own readiness call ``set_init_complete(1)`` — the freq-change and
  LiteDRAM-handshake sim tests now do exactly that, which also makes
  their accept-by-deassert checks a real edge instead of a leftover.

- **DFI BFMs bind a v2.1 bus again — signals beyond the declared
  version are optional** ([#69]). The spec-verification sweep in 0.6.3
  made the BFMs declare the union of the DFI 2.1–6.0 signal catalog
  with `_optional_signals` empty, so every wire was mandatory and a
  DUT implementing DFI v2.1 — no `dfi_alert_n` (v3.0+), no
  `dfi_reset_n` on DDR2, none of the post-2.1 interfaces — died at TB
  construction on `self.bus.alert_n.value = 1` with an
  `AttributeError` on `None`. `DFISlavePHY`, `DFIMasterMC`, and
  `DFIMonitor` now partition the wired union per instance via
  `partition_wired_signals(dfi_version, memory_type)`: required is the
  command/write/read core filtered by `SignalSpec.applies()` (both the
  version axis and the memory axis — `dfi_reset_n` is DDR3+, ras/cas/we
  are the DDR command families), optional is everything else, bound
  when the DUT wires it and skipped when it does not. The slave and
  master take the pair from their `DFIBase` / constructor; the monitor
  grew optional `dfi_version=` / `memory_type=` kwargs. Three failure
  modes got honest errors on the way: a missing *required* wire now
  fails construction with the wire names and the declared pair (it
  used to bind as a silent `None` and crash at first use), the public
  setters (`set_alert_n()`, …) raise the wire's spec lifecycle
  ("dfi_alert_n is defined v3.1..v5.2 (ddr3/ddr4/ddr5)") instead of an
  `AttributeError` from inside cocotb_bus, and a wired-tuple name
  missing from the catalog raises at partition time instead of binding
  unchecked. A full-union bus (the sim shim) partitions to exactly its
  old binding, verified by the unit suite; the reported consumers (the
  pumice top tier and the ddr2-char sims, 83 tests red on 0.6.4) pass
  against the fix.

- Sim-build gitignore matched only `tests/sim/local_sim_build/`, leaving
  Verilator trees under test subdirectories untracked but visible, one
  `git add -A` away from being committed.


## [0.6.4] - 2026-08-17

> **Scope note on the DFI CA work.** The CA maps for DDR5, LPDDR5,
> LPDDR6 and HBM4 are **spec-verified and unit-tested, not
> simulation-exercised** — there is no v5/v6 co-simulation target in
> either repo, so none of this has run against RTL. Treat the
> multi-version and LPDDR support as available for building against,
> not as validated silicon-facing capability. The LPDDR2 path, which
> does have a co-sim consumer, is unchanged by this release.

### Added

- **HBM4 support for the DFI BFM (DFI v6.0)** ([#66]). New `hbm_ca`
  module implements the v6.0 §3.1.2.4 / Table 22 dfi_cmdaddr transport
  for HBM4 — two independent DDR commands per 38-bit word (Row 10b +
  Column 8b + ARFU, rising edge on [18:0] / falling on [37:19]) — with
  pack/unpack, geometry constants, and range checking. Command opcodes
  are out of scope until JESD270-4 is available (DFI defines transport
  only). WCK memberships corrected to v6.0 Table 13: wck_en/wck_toggle
  now include HBM4; wck_cs stays LPDDR5/LPDDR6.

- **HBM4 command opcodes (JESD270-4A Tables 33/34)** ([#66]). With the
  DRAM standard now in the specs area, `hbm4_commands` implements the
  full Row (RNOP/ACT/PREpb/PREab/REFpb/REFab/RFMpb/RFMab/PDE/SRE/PDX)
  and Column (CNOP/RD/RDA/WR/WRA/MRS) encoders/decoders — including
  the 3-edge ACT with RA[14:0] assembly, the REFab-vs-RFMab R8
  discriminator, the RNOP/PDX state aliasing, and the MRS MA/OP bit
  scatter. Golden vectors hand-derived from the truth tables. Still
  out of scope: an HBM4 jedec timing CSV — Table 108 leaves the core
  timing values vendor-defined (the spec fixes only e.g. tREFI=3.9us,
  tPPD=2nCK), so real values need a vendor datasheet.

- **HBM4 timing fill-in sheet** ([#66]). `jedec/hbm4-template.csv.example`
  — the Table 108 / Table 3 parameter set as a loadable template:
  spec-fixed rows carry their values (tREFI, tPPD, tCKSRX), the
  vendor-defined rows say FILL_ME with the HBM4-native symbol named
  per row (tRCDRD/tRCDWR split, L/S variants, ab/pb refresh). Copy to
  `hbm4-<vendor>-<part>.csv` with datasheet values and the suite
  auto-discovers it; the `.example` suffix keeps the unfilled sheet
  out of the profile enumeration. A guard test fills it with dummies
  and runs the real loader; `jedec/*.example` added to package-data
  (the 0.6.1 wheel-data lesson).

- **Declarative CA maps** ([#66]). CA encodings vary per protocol and
  per device, so `ca_map` moves them into data: a `CAMap` describes
  commands as opcode-bit patterns plus field placements (contiguous
  bit runs — non-contiguous scatters like the HBM4 MRS MA/OP
  interleave are just multiple runs), and one `CACodec` engine
  encodes/decodes any map. Maps validate at construction (bus bounds,
  field-width coverage, first-edge distinguishability with declared
  aliases like RNOP/PDX). `camap_from_dict` loads maps from
  JSON-shaped dicts for vendor-specific devices. Ships with
  `HBM4_ROW_CA_MAP`/`HBM4_COL_CA_MAP`, differentially tested
  bit-for-bit against the hand-written `hbm4_commands` golden
  encoders.

- **DDR5 CA map + v6.0 DDR-CA transport packers** ([#66]). The engine
  now matches opcode signatures across ALL edges (validated with a
  same-edge-count streaming constraint), which DDR5 needs: WR/WRA,
  RD/RDA, WRP/WRPA split on the cycle-2 CA10 auto-precharge bit.
  `DDR5_CA_MAP` covers JESD79-5B Table 31 (ACT through MPC/NOP, PDX
  as NOP alias; DES is CS_n-level, RFU rows omitted) with golden
  vectors hand-derived from the truth table. `ca_transport` adds the
  DFI v6.0 §3.1.2 phase-lane packers (`pack/unpack_ddr_cmdaddr`) for
  LPDDR5 (Table 15) and LPDDR6 DDR mode (Table 16); DDR5 (Table 18)
  and LPDDR6 SDR (Table 17) are width-matched passthrough. LPDDR5/
  LPDDR6 *command* maps wait on their base device specs (JESD209-5 /
  LPDDR6) — not in the local archive, and the spec-verified rule
  forbids fabricating truth tables.

- **LPDDR5 and LPDDR6 CA maps** ([#66]). With JESD209-5C and
  JESD209-6 on disk, the v6.0 command path is covered end to end.
  LPDDR5 (Table 201) is a *factory*, `lpddr5_ca_map(bank_org,
  pre_mode=)`, because bank organization rewrites the F1 field
  layout: BG mode (BG[1:0]+BA[1:0]), 16B (BA[3:0]) and 8B (BA[2:0],
  where reads carry burst-start B4 where a bank bit would sit).
  WR32/RD32/DRFM exist only in BG/16B. REF/RFM/DRFM share an R1
  pattern and split on F1, and PRE's two MR75-gated address-sample
  variants are a `pre_mode=` selection rather than an ambiguous map,
  since MR75 is device state and not decodable from the bus.
  Prebuilt `LPDDR5_CA_MAP_BG` / `_16B` / `_8B`. LPDDR6 (Table 254)
  is a single map with fixed BG+BA organization, but every command
  is two clocks — four CA edges (R1/F1/R2/F2) and two `dfi_cmdaddr`
  words. DES/PDX-NT carry no CA pattern (CS framing only) and are
  documented rather than invented. Golden vectors hand-derived from
  both truth tables.

- **CA dispatch to the state model** ([#66]). `ca_dispatch` turns a
  decoded CA command into the BFM's canonical
  `(DRAMCommand, args)` — the same contract `decode_lpddr2_ca`
  already returns, so every protocol reaches `DFISlavePHY` /
  `DFIMonitor` through one interface. It handles what a lookup table
  can't: LPDDR5/6 split ACTIVATE (ACT-1/ACT-2) and MODE REGISTER
  WRITE (MRW-1/MRW-2) pairs are latched across intervening commands
  per JESD209-5C note 4; the flat bank index is composed from
  bank/bank-group fields using widths read from the map (including
  the case where the fields were latched by a *different* command
  than the one being emitted); and auto-precharge/all-banks arrive
  correctly whether the protocol encodes them as distinct commands
  (DDR5 RDA, HBM4 PREab) or as operand bits (LPDDR5/6 AP, AB).
  Translations are explicit per map — no prefix guessing — and a
  test asserts every translated name exists in its map, so map edits
  can't silently orphan a translation. Orphan second halves raise in
  `strict` mode (a slave BFM should surface the violation) and are
  dropped when `strict=False` (a monitor may attach mid-stream).

- **CA decode wired into `DFISlavePHY`** ([#66]). `ca_stream` covers the
  piece where the protocols disagree most — how much bus a command
  occupies. `CACodec.match` reads the edge count off the head edge, so
  one mechanism handles all of it: DDR5 commands are 1-2 SDR words,
  LPDDR5 is one word (both phases), LPDDR6 needs two words, and HBM4
  carries independent row and column streams in lanes of the same
  38-bit word (`HBM4CAStreams`). Feeding is cycle-driven — the BFM
  calls `feed_word` once per DFI cycle — so a command spanning cycles
  simply reports NOP until its last word lands.

  `DFISlavePHY` takes an opt-in `ca_map=` (plus `ca_map_col=` for
  HBM4); default `None` leaves the ras/cas/we and LPDDR2 paths
  bit-identical. The map is explicit rather than inferred because it
  is not derivable from the DFI signals — LPDDR5's bank organization
  is a device property. Decoded args fold into the `(bank, addr)`
  contract the command handler already speaks (auto-precharge and
  all-banks on addr bit 10, the convention the LPDDR2 decoder already
  targets), so the CA path reuses the existing command handling rather
  than forking it. `_is_lpddr2_family()` gates became a
  `_uses_ca_bus()` predicate covering both CA decoders, which also
  keeps CA protocols off the multi-phase ras/cas/we decoder. When two
  commands complete in one cycle (HBM4 row + column), the extras are
  dispatched rather than dropped.

### Fixed

- **`DFIMonitor` decoded nothing on a CA bus** ([#66]). Its
  `_decode_command` was ras/cas/we only, so a monitor attached to any
  CA-bus DUT reported every command as NOP — not just the new v5/v6
  maps but LPDDR2, which the slave had decoded for some time. Silent,
  and indistinguishable from an idle bus. The monitor now takes the
  same opt-in `ca_map=` / `ca_map_col=` as the slave (default `None`
  keeps the ras/cas/we path bit-identical) and reuses `CAStream` and
  `ca_dispatch` unchanged. Two monitor-specific behaviours: streams are
  built non-strict, so attaching mid-command resyncs instead of raising
  (`CAStream.resyncs` counts it); and the capture is no longer gated
  purely on `cs_n == 0`, because a multi-cycle CA command deasserts CS
  on its continuation cycles by design (DDR5 drives CS_n high on cycle
  2), which would have truncated every one of them — it feeds while CS
  is asserted *or* a command is in flight, skipping idle DES cycles.
  `DFIControlPacket` gains `ca_args` with the decoded fields; `address`
  still carries the raw bus word and `bank` the decoded bank.

### Fixed

- **WCK signal memberships held an enum, not a memory-type set**
  ([#66]). `_WCK = frozenset({LPDDR5, LPDDR6})` was silently shadowed
  by a later `_WCK = SubInterface.WCK_CONTROL` rebinding, so every WCK
  Control signal's `memory_types` was a SubInterface enum. Distinct
  names now, plus a membership regression test.

[#66]: https://github.com/sean-galloway/RTLDesignSherpa-DV/issues/66
[#67]: https://github.com/sean-galloway/RTLDesignSherpa-DV/issues/67
[#69]: https://github.com/sean-galloway/RTLDesignSherpa-DV/issues/69
[#70]: https://github.com/sean-galloway/RTLDesignSherpa-DV/issues/70

### Added

- **`DeficitRoundRobinArbiterMonitor` + `ArbiterCompliance(arbiter_type='drr')`**
  ([#65]). Monitor/compliance support for the RDS-side
  `arbiter_deficit_round_robin` (cost-proportional shares). The 'drr' mode
  never runs the RR mask replay — deficit gating legitimately reorders
  grants — and instead checks windowed SERVED-COST shares against the
  quantum ratio, plus an immediate error on any zero-quantum grant. Three
  correctness details baked in from bring-up: the cost attributed to a
  grant is the previous cycle's sample (the arbitration cycle — the DUT
  pipelines it as `r_cost_arb`, and the completion-cycle `req_cost` may
  already belong to the winner's next frame); windows are only evaluated
  when both the quanta AND the requester set were stable (a window
  straddling an idle->active transition has no single expected
  distribution); and the window scales with client count so a legitimate
  high-cost/low-quantum client's lumpy service does not read as a share
  deviation. Quanta ride the existing packed-config plumbing
  (`max_thresh`), field widths derived from signal width per the
  `_decode_weights` lesson.

## [0.6.3] - 2026-08-09

### Changed

- **APB factories renamed `create_apb_*` -> `create_apb4_*`** ([#64]).
  All seven factory functions (master, slave, monitor, scoreboard,
  components, transformer, sequence) now carry the apb4 prefix for
  protocol-version consistency with the apb5 components and the RDS-side
  `rtl/amba/apb4` rename. The old names remain as thin deprecated aliases
  (`DeprecationWarning`) for one release cycle.

### Fixed

- **`get_paths()` never consulted `RDS_RTL_PATH`**, so the Tier 2
  bfm_acceptance sim tests could not resolve RDS RTL from a DV checkout
  (`env_python` has exported the variable all along). Paths that do not
  exist under this repo now fall back to `RDS_RTL_PATH`.

- **ACK-mode arbiter compliance was one grant behind the RTL** ([#50]).
  `_ack_mode_state[i]['grant_active']` cleared only when `grant_valid` FALLS,
  but an arbiter under continuous load passes the grant straight from one
  client to the next without ever lowering it. The old owner's flag stayed
  set, so that client's next grant failed the rising-edge test, was tagged
  `grant_continuation` rather than `new_grant`, and the compliance model
  skipped it -- no check and no mask update. The model fell one grant behind
  and stayed there: every later grant read as "expected client N, got N+1",
  and the same broken bookkeeping produced 114-146 `unexpected_ack` warnings
  per run. Both symptoms went to zero together.

  `WAIT_GNT_ACK=1` compliance was effectively unusable before this: consumers
  saw 1-6 violations in 7 of 8 runs against correct RTL.

- **Packed arbiter weights were decoded at a hardcoded 4-bit field width**
  ([#62]). The real width is `MAX_LEVELS_WIDTH = $clog2(MAX_LEVELS)`, so every
  field misaligns on a `MAX_LEVELS=8` DUT: `arbiter_round_robin_weighted` with
  `CLIENTS=4, MAX_LEVELS=8` packs 12 bits, four 4-bit reads run past the end,
  and client 3 always decodes as weight 0 — ~125 false
  `wrr_zero_weight_grant` errors per run against a correct arbiter.
  `MAX_LEVELS=16` was unaffected, which is why it went unnoticed. The width now
  comes from the signal, so the DUT itself declares the field size.

  Take it from the value's bit string, **not** `len(sig._range)`: on a vector
  handle that returns the two range endpoints, so a 12-bit signal measures as 2
  and silently falls back to the old hardcoded 4. That fallback is why the
  first attempt at this fix changed nothing.

- **Arbiter compliance model: three defects that failed correct RTL** ([#63]). Every
  round-robin violation the model reported against `rtl/common`'s arbiters was
  its own; the RTL was correct each time. Anyone using
  `ArbiterMonitor`/`ArbiterCompliance` to sign off an arbiter has been reading
  false positives, or has suppressed the error type by name and is reading
  nothing.

  1. **Wrong request vector.** The check was always paired with the *previous*
     cycle's requests — correct for a DUT that registers its grant, wrong for
     one that drives it combinationally, and worth 144-176 "granted a client
     that never asked" violations per run against a combinational arbiter.
     Now selected by a new `registered_grant` constructor argument, default
     `True` (the previous behavior). **Pass `registered_grant=False` for an
     arbiter whose grant is combinational off request.**

  2. **No `r_last_valid` mirror.** Two consecutive grant-less cycles drop a
     round-robin arbiter's priority mask back to reset, so the next grant
     restarts at the lowest requester. `RoundRobinMaskState` cleared only in
     `reset()`, carried its pre-idle winner across the gap, and reported a
     violation on the first grant after any `block_arb` interval.

  3. **ACKs processed live against a replay-built table.** `pending_acks` is
     only written while replaying the queue, so an ACK handled at sample time
     saw a table that did not yet contain its own grant — reported as
     `unexpected_ack`, 100-200 per run. ACKs are now queued (`queue_ack`) and
     replayed in one timestamp-ordered stream with the grants. Level-vs-edge
     was fixed alongside it: only newly-asserted ACK bits count.

### Known issues

- **ACK-mode (`WAIT_GNT_ACK=1`) round-robin compliance still loses a grant**
  ([#50]) — roughly three runs in eight on a 4-client arbiter — and miscounts
  ACKs during single-client saturation. `is_new_grant` is re-derived from `pending_acks`
  instead of read from the transaction type, so a grant to a client that still
  owes an ACK is skipped entirely. The no-ACK path is clean and safe to assert
  on. Details and suggested fix in
  `docs/internal/arbiter-ack-mode-compliance.md`.

[#50]: https://github.com/sean-galloway/RTLDesignSherpa-DV/issues/50
[#62]: https://github.com/sean-galloway/RTLDesignSherpa-DV/issues/62
[#63]: https://github.com/sean-galloway/RTLDesignSherpa-DV/issues/63
[#64]: https://github.com/sean-galloway/RTLDesignSherpa-DV/issues/64
[#65]: https://github.com/sean-galloway/RTLDesignSherpa-DV/issues/65

## [0.6.2] - 2026-08-01

Packaging fix: data files were never installed, so the JEDEC timing CSVs were
missing from every built wheel.

### Fixed

- **`jedec/*.csv` now ship with the package** ([#49]). `pyproject.toml`
  declared which packages to install but not their data files, and setuptools
  ships modules only by default. Because `builtin_timings()` resolves
  `Path(__file__).parent / "jedec"` against the *installed* module, any
  pip-installed build raised `FileNotFoundError` pointing into `site-packages`
  — which reads like a corrupt install rather than a missing declaration. It
  worked from a source checkout, which is why it went unnoticed.

  Five files were affected, so this was not DDR2-specific: `ddr3-1600.csv` was
  unreachable too, along with three docs. `jedec/` has no `__init__.py` and so
  cannot be a `package-data` key; the data is declared on its parent with a
  path glob.

  Downstream, this blocked `test_ddr2_char_uart_simple` in RTLDesignSherpa —
  the sim half of the DDR2 sim/silicon equivalence proof — and everything
  built on it.

### Added

- Vendored JEDEC profiles are enumerated from disk and each one load-tested,
  so a newly added CSV is covered when it lands rather than when someone
  remembers to write a case. A separate check asserts the directory is present
  and non-empty, which is the symptom an installed build shows.

[#49]: https://github.com/sean-galloway/RTLDesignSherpa-DV/issues/49

## [0.6.1] - 2026-07-23

First PyPI release of the 0.6 line — 0.6.0 was tagged but never published, so
`pip install cocotb-framework` had been pinned at 0.5.0 while development ran
ahead. Everything in the 0.6.0 notes below ships here.

### Added

- **`DFI_CMD_TRACE=1`** logs every decoded DFI command with its cycle, bank,
  address, and the row that bank had open at decode time. Complements
  `DFI_WR_TRACE` (data commits) for addressing and page-policy debug. Off by
  default.

## [0.6.0] - 2026-07-22

A full quality audit of every component family and its documentation. Many
convenience entry points (factories, compliance checkers, randomization
managers, protocol scoreboards) raised on their first call or silently did
nothing; those paths now work and are covered by unit tests (505 → 727).

### Breaking

- **`APB5Slave.set_wakeup()` removed; PWAKEUP direction reversed.** Per AMBA
  APB5 (IHI 0024E) PWAKEUP is driven by the *requester*: `APB5Master` now
  asserts it with PSEL and clears it with PSEL, and the slave/monitor only
  observe. Use `APB5Master(wakeup_enable=True)` / `set_wakeup_enable()`. A
  testbench whose DUT drove PWAKEUP toward the master will now see contention.
  `APB5Slave(wakeup_generator=...)` is accepted but ignored with a
  `DeprecationWarning`.
- **`MemoryModel.write()` strobe validation tightened.** A strobe carrying
  more byte-enable bits than `len(data)` now raises `ValueError` instead of
  being silently truncated (the check compared bits against bytes). Callers
  passing at most one strobe bit per byte are unaffected.
- **AXIS5 parity is now odd parity** per AMBA AXI5-Stream TPARITY (was even).
- **Wavedrom transaction boundaries are now enforced** in the CP-SAT model
  rather than only logged, and idle filtering no longer assumes the signal
  names `wr_valid`/`rd_ready` — set `TemporalConstraint.idle_signals` if your
  constraint does not bind those signals.

### Added

- `GAXIComponentBase._build_packet(**field_values)` — an overridable
  packet-construction hook (matching the APB precedent) that every GAXI and
  FIFO pipeline routes through, so a protocol BFM delegating to the GAXI
  pipeline keeps its own packet subclass instead of receiving a plain
  `GAXIPacket`. The `packet_class=` parameter the factories already accepted is
  now honored end-to-end. AXIS4/AXIS5 monitors and slaves use it.
- `GAXIMonitorBase.enable_completed_packet_tracking()` /
  `get_completed_packets(count=None)` — an opt-in completed-packet drain,
  inherited by `GAXIMonitor` and `GAXISlave`, kept separate from `_recvQ` so
  the documented `monitor._recvQ.popleft()` pattern is unchanged. The AXI4,
  AXI5 and AXIL4 compliance checkers consume it.
- `AXI4TimingConfig` and `create_axi4_timing_config()` in
  `components.axi4.axi4_randomization_manager` (the module previously raised
  `ImportError` on any use), plus symmetric AXI4 package exports.
- `APBSignalMixin` (`components.apb.apb_components`) resolving required vs.
  optional signal lists in one place; `APB5Master(wakeup_enable=)`,
  `APBMaster._clear_extension_signals()`.
- `TemporalConstraint.idle_signals` / `skip_boundary_detection` /
  `post_match_cycles` fields; `WaveJSONGenerator(log=)`.
- Arbiter WRR compliance tunables: `wrr_check_window_size`,
  `wrr_check_min_grants`, `wrr_share_tolerance`.

### Fixed

Entry points that previously raised on every call:

- `create_apb_components()` (missing prefix argument, plus a reference to a
  nonexistent APB command handler), `create_gaxi_components()` /
  `create_gaxi_system()` (legacy kwargs leaked into cocotb's `BusMonitor`),
  all five `AXIL4Packet.create_*_packet()` factories and the AXIL4 compliance
  checker's `setup_monitors()` (stale `user_width` argument), `AXI4` /
  `FIFO` / `GAXI` packet delay helpers (called randomizer methods that do not
  exist), `axi4_randomization_manager` (unimportable),
  `AXI4Sequence`-adjacent `finalize_test_with_log_compliance()` (missing
  `io` import), and `axi4.read_transaction(user=...)` (`NameError`).

Silent wrong behavior:

- **APB/APB5 optional signals** (PPROT/PSLVERR/PSTRB and all APB5
  extensions) were in cocotb-bus's *required* list, so binding failed on DUTs
  that omit them; they are optional now.
- **`APBPacket.copy()` left `direction` stale**, so `APBTransaction.next()`
  returned write packets labelled `READ` — every randomized write was
  mis-driven and mis-compared.
- **AXIS4 slaves and monitors never observed a handshake** (`valid_signal` /
  `ready_signal` attributes never existed; the resolver sets `*_sig`), and
  `AXISMaster` could not transmit at all.
- **AXI4/AXI5/AXIL4 packet-level compliance checks never ran**; handshake
  checks were stubs; outstanding-transaction dicts dropped same-ID
  transactions; AXIL4 flagged legal concurrent AR+AW and legal back-to-back
  transfers. WLAST validation was a no-op (it read `packet.last` and discarded
  it); it now checks beat counts against AW commands in arrival order — the
  correct association for AXI4, which removed write-data interleaving.
- **AXIS4 and AXIS5 monitors ran forked receive loops** instead of delegating
  to the GAXI pipeline, the same drift that had rotted the AXIS master's drive
  path; they now delegate, layering TLAST/frame tracking, protocol checks and
  AXIS5 parity on via hooks.
- **`AXI4Scoreboard` could not attach to any framework monitor** and compared
  field names no packet used, so mismatches went undetected.
- **`randomize_fields()` returned `{}`** for every real field name on AXI4 and
  AXI5; AXI4 additionally randomized `awlen`/`awsize`/`awburst`/`awid` through
  the *address* randomizer.
- **Arbiter compliance statistics never accumulated** at the default sampling
  rate, so fairness always read 1.0, starvation flagged every client and WRR
  weight checks reported nothing; the ACK-mode round-robin check and the WRR
  check were unimplemented stubs.
- **`RandomizationConfig` CONSTRAINED mode crashed** on every constrained
  field; `generate_values()` dropped fields with no dependencies.
- **SMBus mid-byte STOP / repeated-START detection was unreachable**, and the
  slave could consume the next transaction's address byte as write data.
- **Wavedrom sampling died silently** when signals were bound after
  `add_constraint()`.
- **AXI5 dropped W beats** in the case AXI4 had already fixed.
- `DFIMasterMC.refresh()` encoded a per-bank LPDDR2/3 REF while the rest of
  the stack treated REF as all-bank.
- **`BaseScoreboard.clear()` now also clears the `mismatched` history list**,
  matching its documented "reset scoreboard state" contract. Previously
  mismatch pairs from a prior test phase survived a `clear()`.
- Default `pstrb` randomization now scales with `strb_width` instead of
  assuming a 32-bit bus; `gaxi_command_handler` no longer aliases memory
  addresses into 64 KiB; `Packet` accepts `field_config=None`;
  `FieldConfig.validate_and_create()` no longer mutates the caller's dict.

### Documentation

- Packaging/docs audit: corrected import paths and class names in README and
  the MkDocs pages (`WavedromSignalBinder`, `TemporalConstraintSolver`,
  `APBCrossbarScoreboard`, `APBGAXIScoreboard.add_gaxi_transaction`, factory
  module paths), added DFI to the README package structure and the docs nav,
  and refreshed the stale `TODO.md` tracker.
- Every component and scoreboard documentation page was rewritten in a
  consistent engineering voice, then re-checked against the source: this pass
  fixed a truncated `apb_gaxi_transformer` page, several runnable-example bugs
  (a missing `Timer` import, an invalid `units='clk'`, a `nonlocal` ordering
  error, a non-terminating perf loop, a read-only `deque.maxlen` assignment,
  impossible sequential-data sample values), and doc contradictions in the
  AXI5 packet, AXI5/AXI4-Lite compliance, and DFI version-behavior pages.
- Added a per-family PDF book generator (`docs/generate_pdfs.sh` +
  `bin/md_to_docx.py`) that renders each BFM's docs to a styled PDF.

## [0.5.0] - 2026-07-07

DFI slave BFM: rdphase/wrphase-aware command decode + physical device-word DRAM
column modeling. These let `DFISlavePHY` faithfully model narrow-device (x16)
DRAM and catch a class of controller column/burst bugs a single-granularity
model was blind to — the bugs behind the on-silicon pumice DDR2 read failure on
the Nexys A7 (fixed controller-side; see RTLDesignSherpa). Backward-compatible:
defaults reduce to the prior behavior.

### Added

- **`DFISlavePHY` physical device-word column model** (issue #31). New
  `dfi_phase_bytes` constructor arg decouples the **DFI phase width** (bus
  slicing, `DFI_RATE`, `rddata_valid` width) from the **device word** (memory +
  column granularity = `memory.bytes_per_line`). `words_per_beat` K =
  `bytes_per_beat / device_bytes` device words pack into each DFI phase.
  `_serve_reads` packs `rddata_bits/dev_bits` device words with `rddata_valid`
  set per DFI phase (`w // K`) so its width stays `DFI_RATE`;
  `_serve_writes_strict` slices per device word; `_handle_command` groups beats
  by `k // (DFI_RATE*K)`; the strict `rddata_en` path returns `DFI_RATE*K` device
  words per asserted cycle. A per-command DRAM-BL device-word column footprint
  then collides when the controller's column stride < BL, so the model
  reproduces the on-silicon x16 write-column overlap. Default
  `dfi_phase_bytes = memory.bytes_per_line` (K=1) is bit-identical to before.
- **`DFISlavePHY` strict write-timing mode** (`strict_write_timing`,
  `write_latency`). Samples `dfi_wrdata` off the wire at exactly
  `command_cycle + write_latency` (faithful DQ-window capture) instead of
  FIFO-committing on any `wrdata_en` — so a controller that presents wrdata late
  fails the read-back, as real DRAM would. Off by default (lenient).
- **`DFISlavePHY` strict read-timing mode** (`strict_read_timing`,
  `read_latency`). Returns `rddata`/`rddata_valid` exactly `read_latency` cycles
  after the controller asserts `dfi_rddata_en` (rddata_en-gated, FIFO-ordered),
  rather than self-timed off CL. Off by default.
- **`raise_on_error` on the AXI4 sequence runners** (`run_axi4_sequence` and the
  engine runner) — turn a sequence mismatch into a hard failure instead of a
  logged warning.

### Fixed

- **`DFISlavePHY` phase-0-only command decode** (issue #30). The decode gate
  tested only phase-0 `cs_n` (`& 1`), silently dropping commands a controller
  places on an upper DFI phase to match a PHY's rdphase/wrphase. Now gates on
  the chip being selected on any phase and decodes ras/cas/we + bank/addr from
  the selected phase (`_active_phase()`); phase-0 traffic unchanged.
- **`dfi_slave_phy` auto-precharge** now actually applied instead of only
  debug-logged.

## [0.4.1] - 2026-07-02

Performance fix release.

### Fixed

- **`MemoryModel.read` O(length × size) → O(length)** (issue #26). `read()`
  evaluated a loop-invariant `np.all(preset_values == 0)` inside its per-byte
  loop, re-scanning the entire memory-sized `preset_values` array on every byte
  of every read. Since BFM slaves call `read()` per beat and `length =
  data_width/8`, wall-time blew up super-linearly with bus width. The all-zero
  test is now cached once (`_preset_all_zero`, recomputed in `expand()`) and the
  per-byte loop is vectorized; stats/warning behavior is unchanged. Impact:
  `stream_core` dw512 config 2h28m→9.28s; DDR2 core-macro `depth_n128`
  >400s (timeout)→9.82s. Speeds up every test using `MemoryModel`, most on wide
  buses.

## [0.4.0] - 2026-06-30

Bug-fix + small-feature release building on 0.3.0. Adds an
engine-faithful pipelined AXI4 sequence runner, fixes a W-beat drop
in `AXI4SlaveWrite` under stall, corrects DFI `DFI_RATE>1` beat
packing on both read and write paths, and adds a single-field
`get_delay()` convenience wrapper to `FlexRandomizer`.

### Added

- **`run_axi4_sequence_engine`** — engine-faithful pipelined runner for
  `AXI4Sequence` (issue #24). Where the existing `run_axi4_sequence`
  drives bursts serially, the new runner mirrors the engine's
  behavior: multiple outstanding transactions in flight, AR/AW
  pipelined ahead of R/B completions, per-burst tracking so ordering
  and burst boundaries stay observable to the scoreboard. Same
  authoring surface (`AXI4Burst` / `AXI4Sequence`) — swap the runner
  to switch modes.
- **`FlexRandomizer.get_delay(field)`** — single-field convenience
  wrapper that returns just the resolved delay for one named field
  without materializing the full randomization dict. Cuts boilerplate
  in call-sites that only need one value.

### Fixed

- **`AXI4SlaveWrite` drops W beats under stall (issue #23).** When the
  pending-write list only contained entries in the
  complete-pending-cleanup state, the W-channel callback took a fast
  return path that discarded incoming W beats instead of buffering
  them against the next AW. Under bursty writer traffic with slow
  scoreboard drain, this manifested as truncated bursts and CRC
  mismatches downstream. Callback now defers cleanup until after any
  in-flight W beats are queued against their AW.
- **DFI `DFI_RATE>1` beat packing on both directions (issue #22).**
  Follow-on to the G-01a decode fix in 0.3.0: reads and writes on
  `DFI_RATE>1` buses now pack the correct number of DRAM beats per
  DFI cycle instead of committing a single beat per cycle. Multi-beat
  AXI bursts through the LPDDR2/3 controller no longer return
  trailing `0x0`. Regression test pins the per-phase pack/slice
  contract for both directions.

## [0.3.0] - 2026-06-23

This release lands the DDR PHY Interface (DFI) BFM for spec versions
2.1 through 5.x — the per-version Strategy + Registry behavior
architecture, all eight semantic-shift areas plumbed end-to-end against
a SystemVerilog wire shim, and the JEDEC timing/state infrastructure
the slave-side BFM uses to model DRAM behavior. The design pressure-
test that preceded the implementation lives in
`docs/internal/dfi-semantic-shifts.md`; the architecture is documented
in commit messages as it landed.

It also lands the LPDDR2/3 CA-bus encoding for both BFM sides, the
LiteDRAM ↔ DFI BFM co-sim end-to-end (with sampler + phase adapter
unit-tested under issue #16), an AXI4 directed-random sequence
authoring layer (issue #20), and a critical `DFISlavePHY`
`DFI_RATE>1` fix that pre-0.3.0 silently dropped every multi-phase
command on the bus (issue #21).

### Fixed — DFISlavePHY DFI_RATE>1 decode (issue #21)

**Critical bug.** Pre-0.3.0 the slave-side BFM gated decode on
`_v(cs_n) == 0`, which is only true when *all* phases are selected.
For typical single-cmd-per-cycle traffic at `DFI_RATE=2` the bus has
`cs_n = 2'b10 = 2` and the decode never ran. The downstream
`_decode_command` further looked up `ras_n / cas_n / we_n` as full
integers (e.g. `2'b11 = 3`) against single-bit decode keys, so even
when decode *did* run every real command silently mapped to NOP. On
top of that, `_serve_writes` read the whole multi-phase wrdata bus as
one beat and overflowed `bytes_per_beat` on commit.

Net effect: any MC driving the bus at `DFI_RATE>1` saw the BFM
appear idle. Writes "succeeded" upstream because the MC's internal
`b_complete` fires independent of any PHY ack, but the BFM memory
model never saw the data. Fresh reads hung indefinitely.

Commits **f8045d7** + **199835f**:

- `cs_n` gate is now `(cs_n & 1) == 0` (phase-0 select).
- `_decode_command` masks each control signal to its LSB before the
  lookup.
- `_serve_writes` walks `wrdata_en` LSB→MSB, popping one pending
  write per active phase, slicing the per-phase data/mask out of the
  packed bus.
- Refactored the two masking concerns into pure helpers
  `decode_phase0_cmd(ras_n, cas_n, we_n)` and
  `slice_phase_wrdata(full_wrdata, full_mask, wrdata_en_bits,
  beat_bytes)` so they can be unit-tested independently.
- Added `tests/unit/test_dfi_slave_phase_masking.py` — 17 unit tests
  covering `DFI_RATE=1` (sanity) and `DFI_RATE=2/4` (regression). Any
  future revert of the masking is caught at unit level, not at the
  consumer.

`tests/unit/` went from 469 → 486 passing.

### Added — AXI4Sequence + run_axi4_sequence (issue #20)

`src/CocoTBFramework/components/axi4/axi4_sequence.py` — a deferred-
execution authoring layer above `AXI4MasterWrite` / `AXI4MasterRead`.
Author canned sequences once (e.g. "random base, then row-hit
follow-ons" or "spray across all banks") in an include module; tests
then pick among them with `FlexRandomizer` and exclude broken ones
until bugs are fixed.

Design philosophy mirrors `GAXISequence`:

- The sequence is **data**, not coroutines. Each entry is an
  `AXI4Burst` describing one bus transaction.
- Execution is a single async function `run_axi4_sequence(seq, ...)`
  that walks the list. Sequences can be regenerated, shuffled, or
  composed without re-authoring the runner.

DDR/SDRAM-aware helpers built in:

- `add_row_hit_burst` — random base then N follow-on column
  increments inside the same row.
- `add_bank_spray` — N bursts across N banks at the same row.
- `add_row_miss_pair` — back-to-back bursts to the same bank but
  different rows (forces PRE→ACT).
- `add_random_workload` — RNG-driven mix using configurable
  W:R / size distributions (the standard "60/40 with
  128B/256B/512B/1024B at 20/20/40/20" pattern).

Cleanup commits along the way:
- **ed3234d** surface write failures; workload alignment + gen_data
  stride fix.
- **efb52a5** 4KB-safe random bursts; fail-fast on missing master.
- **54803a8** MEDIUM/LOW review-item cleanups.
- **3b89324** `docs/AXI4_SEQUENCES.md`.
- **444ac55** + **0491b69** unit tests for builders + runner +
  MEDIUM/LOW coverage.

### Added — LPDDR2/3 CA-bus encoding (commit 20fb5fc)

Both BFM sides (master + slave) now encode and decode the LPDDR2/3
command-address bus per JESD209-2/3 Table 35 + 36. Driven by the
`memory_type` selector on `DFIBase`; the existing DDR2/3/4 path is
unchanged.

### Added — LiteDRAM ↔ DFI BFM co-sim (issue #16)

Real LiteDRAM-emitted DFI traffic now flows through the BFM end-to-
end. Validated across SDR / DDR2 / DDR4 at every supported gear ratio
(commit **db8e20a**), with a dual-clock co-sim harness (commit
**7ace9f3**) where `phy_clk = 4 * mc_clk` for the 1:4 gear. Slave
wrdata FIFO matching fix in **1edb8b5**. Medium-stress soak (full
command coverage on all 4 phases) in **b191cc4**. Cross-validation
of DFI version envelopes v3.1 through v5.2 in **fdef730**.

### Added — DFI BFM (issue #16)

**Core infrastructure** — `src/CocoTBFramework/components/dfi/`

- `dfi_signals.py` — signal envelope for v2.1-v5.x. Encodes 30+
  `SignalSpec` entries with per-spec-revision `min_version` /
  `max_version` and per-memory-type gating. `SUPPORTED_MEMORY_BY_VERSION`
  matrix maps each version to its applicable memory types (DDR1-5,
  LPDDR1-5). `MVP_VERSIONS` / `MVP_MEMORY_TYPES` / `MVP_SUB_INTERFACES`
  define the envelope `validate_configuration()` enforces at BFM init.

- `dfi_base.py` — `DFIBase` chassis. Holds the JEDEC timings,
  `AddressMapping`, sub-interface selection, and the per-version
  `behavior` instance. Validates `(dfi_version, memory_type)` against
  the spec at construction. `beats_per_burst` parameter handles DDR3
  BL=8 with K=2 PHY ratio (4 DFI beats per burst); overridable.

- `dfi_master_mc.py` — `DFIMasterMC` cocotb_bus.BusDriver subclass.
  Primitive API: `activate`, `read`, `write`, `write_data`,
  `write_burst`, `precharge`, `refresh`, `nop`. Plus area-specific
  drivers: `set_ctrlupd_req`, `set_phyupd_ack`, `set_parity_in`,
  `set_freq_change`, `set_disconnect_ack`, `set_phymstr_ack`.

- `dfi_slave_phy.py` — `DFISlavePHY` cocotb_bus.BusMonitor subclass.
  Auto-commits writes after CWL, serves reads CL cycles after RD
  commands, queues reads behind in-flight writes (queue-don't-collide
  semantics). Owns `DramStateModel` for per-bank state + JEDEC timing
  enforcement, and `MemoryModel` for numpy-backed storage. Drives
  PHY-side signals via `set_error`, `set_crc_alert`, `set_phyupd_req`,
  `set_ctrlupd_ack`, `set_training`, `set_parity_check`,
  `set_freq_change_ack`, `set_disconnect_req`, `set_phymstr_req`.

- `dfi_monitor.py` — passive `DFIMonitor` with `side="mc"` /
  `side="phy"` parameter. Per-sub-interface capture queues
  (`command_q`, `write_data_q`, `read_data_q`) populated each cycle.

- `dfi_packet.py` — `DFIControlPacket`, `DFIWriteDataPacket`,
  `DFIReadDataPacket` dataclasses. `DRAMCommand` enum + DDR3 (ras_n,
  cas_n, we_n) encoding table. `DFIControlPacket.from_command()`
  builder handles auto_precharge / all_banks via addr[10].

- `dfi_field_configs.py` — `command_field_config`,
  `write_data_field_config`, `read_data_field_config` builders.

**JEDEC + DRAM modeling** — `src/CocoTBFramework/components/dfi/`

- `jedec_timings.py` — `JedecTimings` dataclass + CSV loader.
  Converts ns values to cycles using ceil at the configured tCK.
  Forward-compatible: unknown parameters preserved in `.extras`.

- `jedec/ddr3-1600.csv` — DDR3-1600 reference (Micron MT41J512M8
  timings, JESD79-3F).

- `jedec/ddr2-650-mt47h64m16hr.csv` — DDR2-650 reference for the
  Micron MT47H64M16HR-25:H part used on Digilent FPGA boards. This
  is the planned first hard-test target once the MC RTL lands.

- `dram_state.py` — `DramStateModel` (per-bank state machine + 8 hard
  JEDEC timing checks + tFAW soft check), `Bank` dataclass, `BankState`
  enum, `ViolationPolicy` with configurable hard/soft/ignore
  categorization. `AddressMapping` for late-binding flat ↔
  (rank, bank, row, col) decode — `row|bank|col` default, configurable
  ordering string supports `row|col|bank` etc. Pattern mirrors
  DRAMsim3's `SetAddressMapping`; the alternative wired-in slicing
  (LiteDRAM's pattern) was deliberately rejected.

**Per-version behavior classes** — `src/CocoTBFramework/components/dfi/behaviors/`

- Strategy + Registry pattern. One method per semantic-shift area
  on the base class; subclasses override areas that change in their
  version. The `VERSION_BEHAVIOR` dict in `registry.py` is the only
  place that maps `DFIVersion` to a behavior class. Adding a new DFI
  revision is one row in the dict.

  - `base.py` — `DFIv2_1Behavior`. All post-v2.1 areas raise
    `NotSupportedInThisVersionError` (subclass of `NotImplementedError`).
    Basic frequency-change sampling (the one v2.1-native area).
  - `v3_1.py` — `DFIv3_1Behavior`. Implements `crc`, `update_request`,
    `update_grant`, `training_step`, `error_event`, `ca_parity_check`
    (v3.0 introductions) plus the v3.1 PHY-requested training mode
    (encoded as `TrainingPhase.PHY_REQUESTED`).
  - `v4_0.py` — `DFIv4_0Behavior`. Implements `phy_takeover`,
    `phy_release`, `disconnect_request`, `disconnect_release` (v4.0
    introductions), plus the v4.0 Ack/Not-Ack `freq_change` split via
    `FreqChangeProtocol` enum decode. Inherits everything else from
    v3.1.
  - `registry.py` — `VERSION_BEHAVIOR` dict + `behavior_for(version)`
    helper. V2_1 → base; V3_1 → v3.1; V4_0 → v4.0; V5_2 → v4.0
    (PHY-Master rename has no behavior implication per the catalog).
    Unknown versions raise loudly at construction.
  - `events.py` — eight frozen dataclasses, one per shift area:
    `CRCEvent`, `UpdateEvent`, `TakeoverEvent`, `DisconnectEvent`,
    `FreqChangeEvent`, `TrainingEvent`, `ErrorEvent`, `CAParityEvent`.
    Pattern-matchable types; enum fields carry kind/phase/protocol/
    state distinctions.
  - `exceptions.py` — `NotSupportedInThisVersionError` with
    machine-readable `(area, version, introduced_in)` fields.

**Custom behavior override**: `DFIBase(behavior=MyCustomV4Behavior())`
bypasses the registry; lets users model board-specific PHY quirks.

**Eight semantic-shift areas, end-to-end plumbed**

Each area added: SignalSpec entries, shim wires, per-area Event
type/enum, slave queue + `_dispatch_behavior_X` helper, master or
slave drive primitives, behavior method implementation, Tier 1 unit
tests, and a Tier 2 cocotb proof test:

- **Error interface** — `dfi_error` + `dfi_error_info`; v3.0+
- **CRC handshake** — `dfi_crc_alert` (active high; mirrors DDR4
  ALERT_n); v3.0+ DDR4
- **Update interface** — `dfi_ctrlupd_req/ack` (v2.1+) and
  `dfi_phyupd_req/ack` (v3.0+). MC-initiated wins when both asserted
  same cycle.
- **Training interface** — `dfi_training_active` + 3-bit
  `dfi_training_phase`. Single-method shape validated after the
  LiteDRAM survey (catalog section 6 risk retired): training is
  parallel hardware under software sequencing; phase distinction is
  data on `TrainingEvent.phase`, not separate methods. Covers
  read/write/DQ/CA/DB leveling phases.
- **CA parity** — `dfi_parity_in` + `dfi_parity_check`; v3.0+ DDR4
- **Frequency change** — `dfi_freq_change_req/ack` (v2.1+) +
  `dfi_freq_change_protocol` (v4.0+; 2-bit Basic/Ack/NotAck variant).
  First multi-version implementation: v2.1 base emits BASIC; v4.0
  override decodes protocol field.
- **Disconnect Protocol** — `dfi_disconnect_req/ack`; v4.0+ only
- **PHY Master/Managed Interface** — `dfi_phymstr_req/ack`; v4.0+ only

### Added — SystemVerilog wire shim

- `tests/sim/rtl/dfi/dfi_shim.sv` — pure-passthrough shim with all
  29 DFI signals exposed on both MC- and PHY-facing ports. Lets two
  monitors (or master + slave) verify the same packet stream lands on
  both sides without simulating actual logic between them. Parameters:
  `ADDR_WIDTH`, `BANK_WIDTH`, `CS_WIDTH`, `CTRL_WIDTH`, `DATA_WIDTH`,
  `DATA_EN_WIDTH`, `DATA_MASK_BITS`, `RD_VALID_WIDTH`,
  `ERROR_INFO_WIDTH`, `TRAINING_PHASE_WIDTH`.

### Added — Tests

- **104 new Tier 1 unit tests** covering signal-envelope validation,
  packet builders, field configs, JEDEC CSV loader, ViolationPolicy,
  DramStateModel (incl. tFAW windowing), AddressMapping (geometry
  parsing, bit-slice ordering, round-trip), DFIBase configuration
  + behavior selection + custom override, all 11 behavior methods on
  all three behavior classes, all 8 Event dataclass shapes.

- **11 new Tier 2 cocotb sim tests** (in 10 distinct sim builds):
  dual-monitor round-trip, master primitive sequence, end-to-end
  write/read loopback, BL=8 burst, and 7 proof-of-life tests covering
  every semantic-shift area against the wire shim through verilator.

### Documentation

- `docs/internal/dfi-semantic-shifts.md` — design catalog of every
  shift area, written before any code, used as the pressure-test for
  the per-version-class architecture. Section 6's open question on the
  training method shape was retired by the LiteDRAM survey + the
  implementation that landed.

### Changed

- **`SUPPORTED_MEMORY_BY_VERSION` scoped to v2.1-v5.x.** v6.0 dropped
  DDR1-4 + LPDDR1-4 — that's a sufficient discontinuity to be a future
  BFM generation, not an extension of this one. v6.0 / LPDDR6 / HBM4
  removed from the active scope; research preserved in the memory note.

- **`MVP_VERSIONS` widened to {V2_1, V3_1}** and **`MVP_MEMORY_TYPES`
  widened to include DDR4** — needed for the v3.0 error/CRC/CA-parity
  proofs. Phase 2 will further widen for v4.0/v5.2.

### Reference (cloned alongside this repo, not in-repo)

- LiteDRAM at `../mem-ctrl-ref/litedram/` — open-source DDR1-4 + LPDDR4
  controller in Python+Migen. Reference for the per-bank state machine
  pattern, refresh scheduling, vendor PHY shim layering. Does **not**
  implement DFI v3.0+ training signals (uses CSR-only training instead).
- DRAMsim3 at `../mem-ctrl-ref/DRAMsim3/` — UMD DRAM simulator with 60+
  JEDEC chip configs. Reference for the late-binding `AddressMapping`
  pattern we adopted (vs LiteDRAM's wired-in slicing).

### Tests

- **Tier 1**: 359 unit tests pass in <1 second
- **Tier 2**: 11 cocotb sim tests pass across 10 verilator builds
  in ~7 seconds fresh / <2 seconds cached

## [0.2.0] - 2026-06-09

This release lands the methodology-review followups (#6–#15) plus a
substantial test-infrastructure rollup that wasn't tracked by its own
issues — see the **Test infrastructure** section at the bottom for what
was rolled in alongside the issue-tracked work. The BFM source-of-truth
changes are the issue-tracked items; the infrastructure rollup gives
the DV repo a regression that can validate those changes (and future
ones) without depending on the RDS \`val/\` suite.

### Breaking changes (BFM API)

The breaking-change details are documented inline in each entry below;
high-level summary for downstream migration:

- **APB5Master.send()** now returns after queueing instead of after the
  bus transaction completes. Use \`busy_send()\` for completion semantics.
  (#15 Phase A — matches what APB4 callers already had.)
- **APB5Slave** \`ready_delay\` is now measured from PSEL detection (was
  PENABLE rising). Observable 1-cycle timing difference for cycle-precise
  testbenches. (#15 Phase B)
- **APBSlave** now dispatches monitor transactions via \`self._recv()\` —
  TBs that asserted \`_recvQ\` was empty will see packets now. Strictly
  additive — most consumers benefit.
- MRO changes: \`isinstance(x, APBMaster)\` now matches APB5 masters;
  \`isinstance(x, GAXIComponentBase)\` now matches FIFO BFMs; etc. All
  document'd per-entry below.

### Changed

- **Type annotations on GAXI/FIFO base-class signatures.** Added full
  type annotations to the `__init__` signatures and public methods of
  the ready/valid component bases: `GAXIComponentBase`, `GAXIMonitorBase`,
  `FIFOComponentBase`, `GAXIMaster`, `GAXISlave`, `GAXIMonitor`.
  Introduced `DutHandle = Any` / `ClockSignal = Any` /
  `FieldConfigInput = Union[FieldConfig, dict, None]` type aliases in
  `gaxi_component_base.py` and re-exported them from the modules that
  consume them. Cocotb handle types are kept as `Any` because their
  concrete types vary by simulator backend. No runtime behavior change;
  IDEs and type checkers can now assist downstream BFM authors.
  ([#11](https://github.com/sean-galloway/RTLDesignSherpa-DV/issues/11))

- **APB5 inherits from APB (Monitor + Master + Slave).** Refactored
  `APBMonitor`, `APBMaster`, and `APBSlave` to expose extension hooks;
  `APB5Monitor`, `APB5Master`, and `APB5Slave` now inherit from them.
  Eliminates the parallel `_monitor_recv` edge-detection loops and the
  parallel signal-init boilerplate.
  ([#15](https://github.com/sean-galloway/RTLDesignSherpa-DV/issues/15))

  Hooks added to `APBMonitor`:
  - `_build_packet(...)` — APB5Monitor overrides to return an `APB5Packet`
    with USER/WAKEUP fields populated.

  Hooks added to `APBMaster`:
  - `_default_randomizer_constraints()`
  - `_init_extension_signals()`
  - `_drive_extension_setup_phase(transaction)`
  - `_capture_extension_response(transaction)`

  Hooks added to `APBSlave`:
  - `_default_randomizer_constraints()`
  - `_init_extension_signals()`
  - `_capture_extension_input_fields()`
  - `_drive_extension_response(rand_values)`
  - `_build_packet(...)`

  **APB5Master gains parity with APB4Master**: previously had no
  `transmit_queue`, no `_transmit_pipeline`, no `FlexRandomizer` for
  PSEL/PENABLE delays, no `busy_send` / `reset_bus`. All of these are
  inherited now. The previous direct-drive `_driver_send` is replaced by
  the inherited queued pipeline. APB5Master's `write()` / `read()`
  convenience methods now route through `busy_send`.

  **APB5Slave fixes two latent bugs** that the empty test suite hadn't
  caught: `self.mem.write(line, wdata, strb)` previously passed an int
  for `wdata` and a line index for the address (MemoryModel.write
  requires a byte address and a bytearray — would have raised TypeError);
  `self.mem.read(line)` was missing the required `length` argument. The
  unified flow uses the correct byte-address + bytearray API.

  **Observable APB5 behavior changes:** `ready_delay` is now measured
  from PSEL detection (1 cycle earlier than the old PENABLE-rising
  baseline); memory overflow now auto-expands by default (was previously
  silent failure when `error_overflow=False`); APBSlave now dispatches
  via `self._recv()` (APB5 already did — APB4 picks it up for free).

  Public class names preserved (`APB5Monitor`, `APB5Master`, `APB5Slave`).

  **Breaking change risk (moderate):** users subclassing `APB5Master` /
  `APB5Slave` directly will see MRO changes. `APB5Master.send()`
  previously drove the bus synchronously; now it queues (matches APB4's
  behavior — use `busy_send()` to wait for completion).
  `isinstance(x, APBMaster)` and `isinstance(x, APBSlave)` on APB5
  instances now return True.

- **Shared APB/APB5 constants.** Added
  `components/shared/apb_common.py` with `BASE_APB_SIGNALS`,
  `BASE_APB_OPTIONAL_SIGNALS`, and `PWRITE_DIR`. Both
  `apb/apb_components.py` and `apb5/apb5_components.py` now import these
  rather than re-defining them. APB5's optional-signals list is now
  explicitly expressed as the APB4 set plus an `_APB5_EXTENSION_OPTIONAL_SIGNALS`
  delta. Public module-level names (`apb_signals`, `apb_optional_signals`,
  `apb5_signals`, `apb5_optional_signals`, `pwrite`) preserved.
  ([#8](https://github.com/sean-galloway/RTLDesignSherpa-DV/issues/8),
  superseded by [#15](https://github.com/sean-galloway/RTLDesignSherpa-DV/issues/15)
  which does the full structural extraction via inheritance hooks.)

- **AXISSlave now inherits GAXISlave (was GAXIMonitorBase).** AXIS is a
  ready/valid protocol like every other GAXI consumer; the previous
  inheritance skipped the structured pipeline state machine, the
  `pipeline_debug` plumbing, and `_set_ready` from `GAXISlave`, and
  reimplemented `_monitor_recv` on top of the bare monitor base. Now
  inherits `GAXISlave`; the AXIS `_monitor_recv` override is preserved
  for TLAST/frame tracking. `AXIS5Slave` picks up the change transitively
  (it inherits `AXISSlave`).

  Also fixed two latent bugs in the same constructor:
  - Duplicate `complete_base_initialization()` call (super already calls it).
  - `randomizer`, `memory_model`, and `pipeline_debug` were stored as
    attributes *after* `super().__init__()` instead of being forwarded —
    meaning the base never received them. Now forwarded properly.

  ([#7](https://github.com/sean-galloway/RTLDesignSherpa-DV/issues/7))

  **Breaking change risk (low):** users doing `isinstance(x, GAXIMonitorBase)`
  on an AXIS slave still match transitively. Users subclassing `AXISSlave`
  and overriding init may need to review forwarding.

- **Canonical `protocol_type` set.** Added
  `components/shared/protocol_types.py` providing `PROTOCOL_TYPES`
  (frozenset) and `validate_protocol_type()`. `GAXIComponentBase` and
  `FIFOComponentBase` now validate against this single source of truth
  instead of carrying their own hard-coded lists. Adding a new channel
  type now requires editing one file. No public API change.
  ([#9](https://github.com/sean-galloway/RTLDesignSherpa-DV/issues/9))

- **Framework kwarg stripping helper.** Added
  `components/shared/init_kwargs.py` with `FRAMEWORK_KWARGS` canonical
  tuple and `strip_framework_kwargs()` / `pop_framework_kwargs()` helpers.
  `GAXIMaster.__init__` and `GAXIMonitorBase.__init__` now call the helper
  instead of open-coding the `for param in custom_params: kwargs.pop(...)`
  dance. Adding a new framework kwarg now requires updating one tuple.
  ([#10](https://github.com/sean-galloway/RTLDesignSherpa-DV/issues/10))

- **`GAXIComponentBase` is now the canonical ready/valid component chassis.**
  `FIFOComponentBase` is a deprecated thin alias for `GAXIComponentBase`.
  `GAXIComponentBase` now accepts `fifo_master` / `fifo_slave` as
  `protocol_type` values and supplies the matching `write_delay` /
  `read_delay` randomizer defaults. Previously the FIFO and GAXI bases
  were ~95% duplicates that drifted independently. Existing imports of
  `FIFOComponentBase` continue to work; `FIFOMaster` / `FIFOSlave` /
  `FIFOMonitor` retain their `FIFOComponentBase` base class. A future
  release will switch the FIFO BFMs to inherit `GAXIComponentBase`
  directly and remove the shim.
  ([#6](https://github.com/sean-galloway/RTLDesignSherpa-DV/issues/6))

  **Breaking change risk (low):** users doing
  `isinstance(x, GAXIComponentBase)` on a FIFO BFM now match (correctly).
  Users subclassing `FIFOComponentBase` directly continue to work.

### Documentation

- **AXI4SlaveRead in-order serialization synchronization assumption.** Audited
  `_generate_read_response_serialized` and `_ar_callback` for the race class
  that previously affected `completion_locks` (PR for #5 / commit `9d6cbc9`).
  No race exists: all mutations of `in_order_active` / `in_order_queue` happen
  between awaits within the coroutine, and cocotb's cooperative scheduler keeps
  them atomic. Added an explicit synchronization note in the docstring and
  inline comments so a future maintainer doesn't introduce an across-await
  hazard. No code behavior change.
  ([#13](https://github.com/sean-galloway/RTLDesignSherpa-DV/issues/13))

- **AXI4SlaveWrite AW/W callback synchronization invariant.** Audited
  `_aw_callback`, `_w_callback`, `_match_orphaned_w_packets`, and
  `_complete_write_transaction` for races on `pending_transactions`,
  `orphaned_w_packets`, and `w_transaction_queue`. No race exists: callbacks
  are sync `def`s (cannot await), `_complete_write_transaction`'s critical
  section is guarded by the per-ID `completion_locks`, and the `finally`
  cleanup uses `list.remove` (atomic between awaits). Added a synchronization
  invariant block in `__init__` and "MUST remain sync" notices on each
  callback's docstring so a future maintainer doesn't introduce an
  across-await hazard by converting them to `async def`. No code behavior
  change.
  ([#14](https://github.com/sean-galloway/RTLDesignSherpa-DV/issues/14))

- **BFM class conventions.** Added a "BFM Class Conventions" section to
  `docs/components/components_overview.md` explaining the Slave-via-BusMonitor
  pattern (every Slave BFM inherits `cocotb_bus.BusMonitor` even though it
  drives response signals — `cocotb_bus` has no "responder" base class, so
  `BusMonitor` is reused as a chassis). Added docstring pointers to
  `APBSlave`, `APB5Slave`, and `GAXISlave` so the convention is discoverable
  from the source.
  ([#12](https://github.com/sean-galloway/RTLDesignSherpa-DV/issues/12))

### Test infrastructure (not tracked by individual issues — rolled in)

The following work landed alongside the issue-tracked refactors to give
the DV repo a regression that can validate the BFM changes (and future
ones) without depending on the RDS `val/` suite. It wasn't filed as
individual issues; documented here for visibility.

- **Tier 1 pytest suite** (`tests/unit/`) — 123 tests, runs in <1s, no
  simulator required. Covers `MemoryModel` API contract, `protocol_types`
  (#9), `init_kwargs` (#10), `apb_common` (#8), `FieldConfig`,
  `FlexRandomizer`, packet construction, inheritance hooks (#15), and
  inheritance structure (#6, #7, #15). **Found and fixed a real bug**:
  `APBMaster._default_randomizer_constraints` was returning `[0, 0]`
  (list) bin pairs instead of `(0, 0)` (tuples), which `FlexRandomizer`
  rejects. Pre-existed #15. Now fixed and guarded by regression test.

- **Tier 2 sim test scaffolding** (`tests/sim/`) — `conftest.py` with
  prerequisite detection (skips cleanly when `cocotb-test` or a Verilog
  simulator is missing, so unit tests still run on bare metal); vendored
  snapshot of RDS `bin/TBClasses/` at commit `7aee11af` under
  `tests/sim/TBClasses/` so `from TBClasses.shared.tbbase import TBBase`
  works without an RDS submodule; curated RTL snapshot under
  `tests/sim/rtl/` (105 SV files, 3.6 MB) including bridges from
  `projects/components/bridge/`, the APB crossbar, and converters.

- **6 new BFM-stress bridges** — generated via the RDS bridge generator
  from TOML specs in `tests/sim/bridge_specs/`. Each has ≥ 8 ports and
  ≥ 2 masters, covering the full AMBA4 master×slave protocol matrix.
  Bridges: `bridge_a_axi4_widthmix_4x4`, `bridge_b_axi4_axil_3x5`,
  `bridge_c_dma_heavy_3x6`, `bridge_d_axil_emphasis_4x4`,
  `bridge_e_grand_mix_5x5`, `bridge_f_fanout_2x8`.

- **Sophisticated concurrent testbench infrastructure**
  (`tests/sim/bridges/tbclasses/`) — generic TOML-driven `ConcurrentBridgeTB`
  that auto-builds the right BFM topology for any bridge, pre-seeds
  slave MemoryModels with a misroute-detection pattern, and exposes 4
  concurrency-stress helpers (`parallel_storm`, `same_id_storm`,
  `cross_protocol_race`, `read_response_race`). Cross-master scoreboard
  with per-(master, slave) tally and per-`(master, txn_id)` read-response
  matching. 8 concurrent stress tests targeting specific BFM
  synchronization paths from v0.1.1 (#3, #4, #5) and this release (#15).

- **`env_python`** — DV-appropriate environment setup script. Activates
  the venv, puts `src/` and `tests/sim/` on `PYTHONPATH`, auto-detects
  `RDS_RTL_PATH`, exposes test aliases (`ptu` / `pts` / `ptw` / `ptwp` /
  etc.) mirroring RDS's convention. Replaces a copy of RDS's env script
  that had a lot of irrelevant exports.

- **`pyproject.toml [sim]` optional dep group** — `cocotb-test`,
  `pytest-xdist`, `pytest-asyncio`, `pytest-rerunfailures`, `GitPython`,
  `tomli` (Python 3.10 fallback). Install with `pip install -e ".[sim]"`.

- **`TODO.md`** — root-level project tracker linking each open issue to
  its target release and status. Will move to GitHub Projects later.

## [0.1.1] - 2026-06-01

### Fixed

- **AXIL4SlaveRead/Write `base_addr` offset.** Incoming AR/AW addresses are
  absolute (post-decode); the slaves now subtract `base_addr` before
  indexing the memory model. A new `base_addr` kwarg mirrors the existing
  `AXI4SlaveRead/Write` API. Without this fix, slaves at non-zero base
  addresses returned `0xDEADDEAD` or `SLVERR`.
  ([#1](https://github.com/sean-galloway/RTLDesignSherpa-DV/issues/1),
  commit [`2e7e825`](https://github.com/sean-galloway/RTLDesignSherpa-DV/commit/2e7e825))

- **AXIL4SlaveWrite AW/W pairing.** Replaced single-depth `pending_aw` /
  `pending_w` slots with `_aw_queue` / `_w_queue` FIFOs so pairs drain
  strictly in arrival order. Fixes silent AW/W mis-pairing under
  interleaved burst patterns from upstream burst-decomposing shims (e.g.
  `axi4_to_axil4_wr`).
  ([#2](https://github.com/sean-galloway/RTLDesignSherpa-DV/issues/2),
  commit [`2e7e825`](https://github.com/sean-galloway/RTLDesignSherpa-DV/commit/2e7e825))

- **AXI4/AXI5/AXIL4 master BFM response pickup race.** Each master BFM
  now routes incoming R/B packets through a monitor callback into per-ID
  deques (AXI4/AXI5: keyed on `RID`/`BID`) or a FIFO of waiter slots
  (AXIL4: keyed on issue order). `read_transaction` /
  `write_transaction` pop from their own queue/slot rather than indexing
  into the shared `_recvQ`. Fixes the silent failure where concurrent
  `cocotb.start_soon`-dispatched transactions all received the same
  response packet. Sequential callers see zero behavior change.
  ([#3](https://github.com/sean-galloway/RTLDesignSherpa-DV/issues/3),
  commit [`e5ebf7b`](https://github.com/sean-galloway/RTLDesignSherpa-DV/commit/e5ebf7b))

- **AXI4/AXI5/AXIL4 MasterWrite AW+W serialization.** Each master-write
  BFM now wraps `(send AW, send all W beats)` in a
  `cocotb.triggers.Lock`. Concurrent same-ID writes no longer interleave
  W beats on the wire (AXI W has no ID; slaves match by AWLEN/WLAST
  ordering, so interleaving silently delivers each transaction's data
  to the wrong destination). Sequential callers see an uncontended
  lock — zero behavior change.
  ([#4](https://github.com/sean-galloway/RTLDesignSherpa-DV/issues/4),
  commit [`e5ebf7b`](https://github.com/sean-galloway/RTLDesignSherpa-DV/commit/e5ebf7b))

- **AXI4/AXI5 SlaveWrite Lock primitive.** Replaced `asyncio.Lock` with
  `cocotb.triggers.Lock` in per-ID `completion_locks`. `asyncio.Lock` is
  unusable under cocotb's scheduler — `get_event_loop()` returns `None`,
  so `acquire()` raises `AttributeError: 'NoneType' object has no
  attribute 'create_future'` on first contention. The bug was latent in
  v0.1.0 because master-side concurrency was effectively blocked by the
  response-pickup race fixed in #3; with that fix in place, the
  slave-side path becomes reachable.
  ([#5](https://github.com/sean-galloway/RTLDesignSherpa-DV/issues/5),
  commit [`9d6cbc9`](https://github.com/sean-galloway/RTLDesignSherpa-DV/commit/9d6cbc9))

### Documentation

- MkDocs site live at <https://sean-galloway.github.io/RTLDesignSherpa-DV/>,
  with site logo, favicon, and complete API reference for all protocol
  BFMs.

## [0.1.0] - 2026-03-22

### Added
- Initial extraction from RTLDesignSherpa monorepo
- Protocol BFM components: AXI4, AXI5, AXI4-Lite, APB, APB5, AXI-Stream, FIFO, GAXI, SMBus, UART
- Testbench base classes with TBBase foundation (clock, reset, logging, safety monitoring)
- Transaction verification scoreboards
- Wavedrom waveform visualization utilities
- Flexible randomization framework
- Memory model for complex verification scenarios
- PyPI packaging with `pip install cocotb-framework`
