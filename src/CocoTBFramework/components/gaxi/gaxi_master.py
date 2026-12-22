# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2024-2025 sean galloway
#
# RTL Design Sherpa - Industry-Standard RTL Design and Verification
# https://github.com/sean-galloway/RTLDesignSherpa
#
# Module: GAXIMaster
# Purpose: GAXIMaster with Integrated Structured Pipeline
#
# Documentation: bin/CocoTBFramework/README.md
# Subsystem: framework
#
# Author: sean galloway
# Created: 2025-10-18

"""
GAXIMaster with Integrated Structured Pipeline

Maintains all existing functionality and timing while adding better
debugging and error recovery through structured pipeline phases.
"""

from __future__ import annotations

from collections import deque
from logging import Logger
from typing import Any, Optional

import cocotb
from cocotb.triggers import RisingEdge, Timer
from cocotb.utils import get_sim_time
from cocotb_bus.drivers import BusDriver

from ..shared.flex_randomizer import FlexRandomizer
from ..shared.init_kwargs import strip_framework_kwargs
from ..shared.master_statistics import MasterStatistics
from ..shared.memory_model import MemoryModel
from .gaxi_component_base import (
    ClockSignal,
    DutHandle,
    FieldConfigInput,
    GAXIComponentBase,
)

# READY wait past which a GAXIMaster fails the test (issue #93). Real designs
# hold READY low for thousands of cycles (a bridge 8:1 downsize ~2047, an onyx
# WriteUnique past 1000), so this is a deadlock backstop, not a latency bound.
DEFAULT_STALL_FAIL_CYCLES = 100_000


class GAXIMaster(GAXIComponentBase, BusDriver):
    """
    GAXI Master with integrated structured pipeline for better debugging and error recovery.

    Inherits common functionality from GAXIComponentBase:
    - Signal resolution and data driving setup
    - Unified field configuration handling
    - Memory model integration using base MemoryModel directly
    - Statistics and logging patterns

    Enhanced pipeline features:
    - Structured phase transitions with debugging
    - Better error recovery and timeout handling
    - Optional pipeline debugging for troubleshooting
    - Maintains exact timing compatibility with existing code
    """

    # class default too, for instances built without __init__ (unit tests)
    stall_fail_cycles: Optional[int] = DEFAULT_STALL_FAIL_CYCLES

    def __init__(
        self,
        dut: DutHandle,
        title: str,
        prefix: str,
        clock: ClockSignal,
        field_config: FieldConfigInput,
        timeout_cycles: int = 1000,
        stall_fail_cycles: Optional[int] = DEFAULT_STALL_FAIL_CYCLES,
        mode: str = "skid",
        bus_name: str = "",
        pkt_prefix: str = "",
        multi_sig: bool = False,
        randomizer: Optional[FlexRandomizer] = None,
        memory_model: Optional[MemoryModel] = None,
        log: Optional[Logger] = None,
        super_debug: bool = False,
        pipeline_debug: bool = False,
        signal_map: Optional[dict] = None,
        protocol_type: str = "gaxi_master",
        packet_class: Optional[type] = None,
        **kwargs: Any,
    ) -> None:
        """
        Initialize GAXI Master with structured pipeline support.

        Args:
            dut: Device under test
            title: Component title/name
            prefix: Bus prefix
            clock: Clock signal
            field_config: Field configuration
            timeout_cycles: READY wait, in cycles, after which the stall is
                logged and counted. A report only: VALID stays asserted.
            stall_fail_cycles: READY wait, in cycles, after which the master
                fails the test with AssertionError (issue #93). None turns it
                off. Default DEFAULT_STALL_FAIL_CYCLES. Can also be set on the
                instance, e.g. on an AXI4 requester's aw_channel.
            mode: Protocol mode ('skid', 'blocking', etc.)
            bus_name: Bus/channel name
            pkt_prefix: Packet field prefix
            multi_sig: Whether using multi-signal mode
            randomizer: FlexRandomizer instance for delays
            memory_model: Memory model for testing
            log: Logger instance
            super_debug: Enable detailed debugging
            pipeline_debug: Enable pipeline-specific debugging
            signal_map: Optional manual signal mapping
            packet_class: Optional Packet subclass produced by create_packet()
                          (None = GAXIPacket). See GAXIComponentBase._build_packet.
            **kwargs: Additional arguments for BusDriver
        """
        # Initialize base class with all parameters preserved
        GAXIComponentBase.__init__(
            self,
            dut=dut,
            title=title,
            prefix=prefix,  # Keep for our internal signal discovery
            clock=clock,
            field_config=field_config,
            protocol_type=protocol_type,
            mode=mode,
            bus_name=bus_name,
            pkt_prefix=pkt_prefix,
            multi_sig=multi_sig,
            memory_model=memory_model,
            randomizer=randomizer,
            log=log,
            super_debug=super_debug,
            signal_map=signal_map,
            packet_class=packet_class,
            **kwargs
        )

        self.timeout_cycles = timeout_cycles
        self.stall_fail_cycles = stall_fail_cycles

        # Pipeline logging and state tracking
        self.pipeline_debug = pipeline_debug or super_debug
        self.pipeline_state = "idle"
        self.reset_occurring = False  # Track reset state
        self.phase_timings = {}
        self.phase_statistics = {
            'phase1_count': 0,
            'phase2_count': 0,
            'phase3_count': 0,
            'timeout_count': 0,
            'error_count': 0
        }

        # Strip framework-only kwargs (and `prefix`, since we're about to pass
        # an explicit empty prefix to cocotb) before forwarding to BusDriver.
        # See components/shared/init_kwargs.py for the canonical set.
        strip_framework_kwargs(kwargs, extra=('prefix',))

        # CLEAN APPROACH: Explicitly pass empty prefix to cocotb
        # Our signal lists already contain full signal names
        BusDriver.__init__(self, dut, '', clock, **kwargs)

        # Validate log parameter - MUST be provided from TBBase
        if log is None:
            raise ValueError(
                f"GAXIMaster '{title}': log parameter is required!\n"
                "  You must pass a logger from TBBase:\n"
                "    tb = MyTestbench(dut)  # Inherits from TBBase\n"
                "    master = create_axi4_master_wr(dut, ..., log=tb.log)\n"
                "  Do NOT rely on self._log - it doesn't exist in this context."
            )

        self.log = log

        # Complete base class initialization now that bus is available
        self.complete_base_initialization(self.bus)

        # Master-specific statistics
        self.stats = MasterStatistics()

        # Pipeline queues - exact working cocotb pattern
        self.transmit_queue = deque()
        self.sent_queue = deque()
        self.transmit_coroutine = None
        self.transfer_busy = False

        # Initialize signals safely without async
        self._initialize_signals()

        self.log.info(f"GAXIMaster '{title}' initialized: mode={mode}, "
                        f"multi_sig={self.use_multi_signal}, "
                        f"pipeline_debug={self.pipeline_debug}")

    def _initialize_signals(self):
        """Initialize signals to safe values - NO ASYNC"""
        try:
            # Initialize valid signal using modern signal resolver
            if hasattr(self, 'valid_sig') and self.valid_sig is not None:
                self.valid_sig.setimmediatevalue(0)

            # Clear data signals using unified data driver
            self.clear_signals_unified()

        except Exception as e:
            self.log.error(f"GAXIMaster '{self.title}': Error initializing signals: {e}")

    def _log_pipeline_transition(self, from_state: str, to_state: str, reason: str = "", **context):
        """Log pipeline state transitions with timing"""
        if self.pipeline_debug:
            current_time = get_sim_time('ns')
            self.pipeline_state = to_state
            self.phase_timings[to_state] = current_time

            context_str = ", ".join(f"{k}={v}" for k, v in context.items()) if context else ""
            reason_str = f" ({reason})" if reason else ""
            context_suffix = f" [{context_str}]" if context_str else ""

            self.log.debug(f"Master({self.title}) Pipeline: {from_state} -> {to_state}{reason_str}{context_suffix} @ {current_time}ns")

    async def reset_bus(self):
        """Reset bus with enhanced pipeline state management"""
        self.log.debug(f"Master({self.title}): resetting the bus")
        self._log_pipeline_transition("any", "reset", "bus reset requested")

        # Reset valid signal
        self._assign_valid_value(value=0)

        # Reset field signals using unified data driver
        self.clear_signals_unified()

        self.reset_occurring = True
        await RisingEdge(self.clock)
        await RisingEdge(self.clock)
        await RisingEdge(self.clock)
        await RisingEdge(self.clock)
        self.reset_occurring = False

        # Clear queues and reset pipeline state
        self.transmit_queue = deque()
        self.sent_queue = deque()
        self.transmit_coroutine = None
        self.transfer_busy = False

        self._log_pipeline_transition("reset", "idle", "reset complete")

    async def _driver_send(self, transaction, sync=True, hold=False, **kwargs):
        """
        Enhanced driver send with pipeline state tracking.
        Maintains exact cocotb driver interface and timing.
        """
        # Add transaction to queue
        self.log.debug(f'Master({self.title}): Adding transaction to queue: {transaction.formatted(compact=True)}')
        self.transmit_queue.append(transaction)

        self._log_pipeline_transition("idle", "queued", "transaction added",
                                    queue_length=len(self.transmit_queue))

        # Start transmission pipeline if not already running
        if not hold and not self.transmit_coroutine:
            self.log.debug(f'Master({self.title}): Starting new transmit pipeline, queue length: {len(self.transmit_queue)}')
            self.transmit_coroutine = cocotb.start_soon(self._transmit_pipeline())

    def _drive_signals(self, transaction):
        """Drive signals using unified data driving strategy"""
        try:
            return self.drive_transaction_unified(transaction)
        except Exception as e:
            self.log.error(f"Error driving signals: {e}")
            return False

    def _assign_valid_value(self, value):
        """Set valid signal with pipeline state awareness"""
        if hasattr(self, 'valid_sig') and self.valid_sig is not None:
            self.valid_sig.value = value
            if self.pipeline_debug:
                self.log.debug(f"Master({self.title}): valid <= {value}")

    def _clear_data_bus(self):
        """Clear data signals"""
        self.clear_signals_unified()

    async def _transmit_pipeline(self):
        """
        Enhanced transmission pipeline with structured phases and debugging.

        Maintains exact timing behavior while adding structured phases,
        better error recovery, and optional debugging.
        """
        self.log.debug(f'Master({self.title}): Transmit pipeline started, queue length: {len(self.transmit_queue)}')
        self._log_pipeline_transition("queued", "pipeline_active", "starting transmission pipeline")

        self.transfer_busy = True
        await self.wait_cycles(1)  # Exact original timing

        while len(self.transmit_queue):
            transaction = self.transmit_queue.popleft()
            transaction.start_time = get_sim_time('ns')

            self._log_pipeline_transition("pipeline_active", "transaction_start", "processing transaction",
                                        transaction_id=id(transaction))

            # Record transaction start for statistics
            start_time = self.stats.record_transaction_start()

            try:
                # Phase 1: Apply delay with structured error handling
                self._log_pipeline_transition("transaction_start", "phase1", "applying delays")
                await self._xmit_phase1()

                # Phase 2: Drive signals and wait for handshake
                self._log_pipeline_transition("phase1", "phase2", "driving signals and waiting for handshake")
                success = await self._xmit_phase2(transaction)

                if not success:
                    self._log_pipeline_transition("phase2", "error_recovery", "handshake failed or timeout")
                    continue  # Skip to next transaction

                # Phase 3: Complete transfer
                self._log_pipeline_transition("phase2", "phase3", "completing transfer")
                await self._xmit_phase3(transaction)

                # Complete statistics recording
                bytes_transferred = self._calculate_bytes_transferred(transaction)
                self.stats.record_transaction_complete(start_time, bytes_transferred)

                self._log_pipeline_transition("phase3", "transaction_complete", "transaction successful")

            except AssertionError:
                # a test failure (the stall bound): never swallowed, or the
                # test passes on a stalled bus (issue #93)
                self.stats.record_transaction_failed("stall", "READY never came")
                self.phase_statistics['error_count'] += 1
                self.transfer_busy = False
                self.transmit_coroutine = None
                raise
            except Exception as e:
                self.log.error(f"Master({self.title}) Pipeline exception: {e}")
                self._log_pipeline_transition("any", "error_recovery", f"exception: {e}")

                # Error recovery - ensure signals are clean
                self._assign_valid_value(0)
                self._clear_data_bus()
                self.stats.record_transaction_failed("pipeline_exception", str(e))
                self.phase_statistics['error_count'] += 1

        self.log.debug(f"Master({self.title}) Transmit pipeline completed")
        self._log_pipeline_transition("pipeline_active", "idle", "queue empty")

        self.transfer_busy = False
        self.transmit_coroutine = None

        # Ensure signals are deasserted at the end
        self._assign_valid_value(0)
        self._clear_data_bus()

    async def _xmit_phase1(self):
        """
        Phase 1: Apply delay with enhanced debugging and statistics.
        Maintains exact original timing and logic.
        """
        # Debug-only (see gaxi_slave): every read of phase_start is inside
        # `if self.pipeline_debug`, so this was a simulator round-trip per
        # phase per cycle for a value that is normally discarded.
        phase_start = get_sim_time('ns') if self.pipeline_debug else 0
        self.phase_statistics['phase1_count'] += 1

        # Get delay from randomizer - exact original logic
        delay_dict = self.randomizer.next()
        valid_delay = delay_dict.get('valid_delay', 0)

        if self.pipeline_debug:
            self.log.debug(f"Master({self.title}) Phase1: applying delay {valid_delay} cycles")

        if valid_delay > 0:
            # Deassert valid and clear data - exact original logic
            self._assign_valid_value(0)
            self._clear_data_bus()
            await self.wait_cycles(valid_delay)

        if self.pipeline_debug:
            phase_duration = get_sim_time('ns') - phase_start
            self.log.debug(f"Master({self.title}) Phase1: completed in {phase_duration}ns")

    async def _xmit_phase2(self, transaction):
        """
        Phase 2: Drive signals and wait for handshake with enhanced error handling.
        Maintains exact original timing and logic.

        Returns:
            bool: True if handshake successful, False if timeout or error
        """
        # Debug-only (see gaxi_slave): every read of phase_start is inside
        # `if self.pipeline_debug`, so this was a simulator round-trip per
        # phase per cycle for a value that is normally discarded.
        phase_start = get_sim_time('ns') if self.pipeline_debug else 0
        self.phase_statistics['phase2_count'] += 1

        # Drive signals for this transaction
        if not self._drive_signals(transaction):
            self.log.error(f"Failed to drive signals for transaction: {transaction.formatted(compact=True)}")
            self.phase_statistics['error_count'] += 1
            return False

        # Assert valid for this transaction
        self._assign_valid_value(1)

        if self.pipeline_debug:
            self.log.debug(f"Master({self.title}) Phase2: signals driven, waiting for handshake")

        # Wait for handshake. A master may not withdraw VALID before the
        # handshake (AXI / valid-ready): once asserted it stays, with its
        # payload, until READY. timeout_cycles is a REPORT, not an abort --
        # past it the master logs the error once, records it in its stats
        # and keeps waiting. Dropping VALID there (the old behaviour) turned
        # a slow DUT into a fake deadlock: an onyx IO WriteUnique that waited
        # longer than 1000 cycles for its AW lost the AW mid-handshake, and
        # onyx, which had granted the write a slot, waited forever for it
        # (basalt TASK-001 step 7 rig, seed 51179). Liveness is the test's
        # monitors' and time limit's call ("timeouts belong to the monitor").
        # stall_fail_cycles is the backstop for a stall that never ends: past
        # it the master fails the test, so a deadlock cannot pass a test that
        # does not wait for the beat itself (issue #93).
        timeout_counter = 0
        reported = False
        while True:
            # Wait for rising edge first
            await RisingEdge(self.clock)
            timeout_counter += 1

            # Check if ready is asserted at this clock edge
            if hasattr(self, 'ready_sig') and self.ready_sig is not None:
                if int(self.ready_sig.value):
                    if self.pipeline_debug:
                        phase_duration = get_sim_time('ns') - phase_start
                        self.log.debug(f"Master({self.title}) Phase2: handshake detected at cycle {timeout_counter}, "
                                     f"duration {phase_duration}ns")
                    if reported:
                        self.log.error(f"Master({self.title}) Phase2: READY after {timeout_counter} cycles "
                                       f"(past timeout_cycles {self.timeout_cycles}); VALID was held")
                    return True
            else:
                # No ready signal - single cycle transfer
                if self.pipeline_debug:
                    self.log.debug(f"Master({self.title}) Phase2: no ready signal, single cycle transfer")
                return True

            if not reported and timeout_counter >= self.timeout_cycles:
                reported = True
                self.log.error(f"Master({self.title}) Phase2: no READY after {self.timeout_cycles} cycles; "
                               "holding VALID (a master may not withdraw it)")
                self.phase_statistics['timeout_count'] += 1
                self.stats.record_timeout()

            if self.stall_fail_cycles is not None and timeout_counter >= self.stall_fail_cycles:
                msg = (f"Master({self.title}) Phase2: no READY after {timeout_counter} cycles "
                       f"(stall_fail_cycles {self.stall_fail_cycles}); failing the test")
                self.log.error(msg)
                raise AssertionError(msg)

    async def _xmit_phase3(self, transaction):
        """
        Phase 3: Complete transfer with enhanced logging and statistics.
        PERFORMANCE: Keep valid asserted if more beats are queued (zero-bubble operation).
        """
        # Debug-only (see gaxi_slave): every read of phase_start is inside
        # `if self.pipeline_debug`, so this was a simulator round-trip per
        # phase per cycle for a value that is normally discarded.
        phase_start = get_sim_time('ns') if self.pipeline_debug else 0
        self.phase_statistics['phase3_count'] += 1

        # Handshake completed – capture completion time
        current_time_ns = get_sim_time('ns')
        transaction.end_time = current_time_ns

        if self.pipeline_debug:
            transaction_duration = current_time_ns - transaction.start_time
            self.log.debug(f"Master({self.title}) Phase3: transaction completed in {transaction_duration}ns")

        self.log.debug(f"Master({self.title}) Transaction completed at {current_time_ns}ns: "
                      f"{transaction.formatted(compact=True)}")

        self.sent_queue.append(transaction)

        # Trigger coverage hooks for completed transaction
        self._trigger_coverage_hooks(transaction, 'tx')

        # PERFORMANCE: Only deassert valid if queue is empty (zero-bubble operation)
        # If more beats are queued, keep valid=1 for back-to-back transmission
        if not len(self.transmit_queue):
            # Deassert valid
            self._assign_valid_value(0)

            # Clear the data bus
            self._clear_data_bus()

            if self.pipeline_debug:
                self.log.debug(f"Master({self.title}) Phase3: queue empty, deasserting valid")
        else:
            if self.pipeline_debug:
                self.log.debug(f"Master({self.title}) Phase3: queue has {len(self.transmit_queue)} beats, keeping valid asserted")

        if self.pipeline_debug:
            phase_duration = get_sim_time('ns') - phase_start
            self.log.debug(f"Master({self.title}) Phase3: cleanup completed in {phase_duration}ns")

    async def wait_cycles(self, cycles):
        """Enhanced wait method with reset awareness"""
        for _ in range(cycles):
            await RisingEdge(self.clock)
            await Timer(200, 'ps')
            if self.reset_occurring:
                if self.pipeline_debug:
                    self.log.debug(f"Master({self.title}): wait_cycles interrupted by reset")
                break

    def _calculate_bytes_transferred(self, packet):
        """Calculate bytes for statistics"""
        total_bits = packet.get_total_bits()
        return (total_bits + 7) // 8

    # Enhanced convenience methods
    async def send(self, packet):
        """Send a packet and wait for completion"""
        await self._driver_send(packet, sync=True)
        # Wait for completion
        while self.transmit_coroutine is not None:
            await RisingEdge(self.clock)
        return True

    async def send_burst(self, packets):
        """Queue EVERY packet, then wait once for the pipeline to drain.

        Use this for a multi-beat burst. `send()` waits for the pipeline to
        go idle before it returns, so a caller looping `await send(beat)`
        hands the driver one beat at a time: the pipeline drains, phase3
        sees an empty queue and deasserts valid, the coroutine exits, and
        the next beat restarts it -- paying `_transmit_pipeline`'s one-cycle
        spin-up again. Valid is therefore never held across two cycles and a
        burst can never stream: max run length is 1 no matter what the
        randomizer profile says, which silently caps every throughput
        measurement taken through this master.

        Queuing the whole burst first is what makes phase3's zero-bubble
        path reachable at all -- it keeps valid asserted precisely when more
        beats are already queued.

        Randomization is NOT bypassed: phase1 runs per packet, so a profile
        with a non-zero valid_delay still gaps between beats. This restores
        contiguity when the profile asks for it; it does not force it.
        """
        packets = list(packets)
        if not packets:
            return True
        # No awaits between enqueues -- _driver_send only appends and
        # start_soon()s the pipeline, and start_soon does not run until this
        # coroutine yields, so the pipeline starts with the full burst
        # already queued.
        for packet in packets:
            await self._driver_send(packet, sync=True)
        while self.transmit_coroutine is not None:
            await RisingEdge(self.clock)
        return True

    async def busy_send(self, transaction):
        """Send a transaction and wait for completion"""
        await self.send(transaction)
        while self.transfer_busy:
            await self.wait_cycles(1)

    def create_packet(self, **field_values):
        """Create a packet with specified field values"""
        return self._build_packet(**field_values)

    # Memory operations using base MemoryModel directly
    async def write_to_memory(self, packet):
        """Write packet to memory using unified memory integration"""
        success, error = self.write_to_memory_unified(packet)
        if not success:
            self.log.error(f"GAXIMaster: Memory write failed: {error}")
            self.stats.record_transaction_failed("memory_write_error", error)
        return success

    async def read_from_memory(self, packet):
        """Read data from memory using unified memory integration"""
        success, data, error = self.read_from_memory_unified(packet, update_transaction=True)
        if not success:
            self.log.error(f"GAXIMaster: Memory read failed: {error}")
            self.stats.record_transaction_failed("memory_read_error", error)
        return success, data

    def get_pipeline_stats(self):
        """Get pipeline-specific statistics"""
        stats = self.phase_statistics.copy()
        stats.update({
            'current_state': self.pipeline_state,
            'queue_depth': len(self.transmit_queue),
            'transfer_busy': self.transfer_busy,
            'pipeline_debug_enabled': self.pipeline_debug
        })
        return stats

    def get_stats(self):
        """Get comprehensive statistics including pipeline stats"""
        stats = self.get_base_stats_unified()
        stats.update({
            'master_stats': self.stats.get_stats(),
            'pipeline_stats': self.get_pipeline_stats()
        })
        return stats

    def enable_pipeline_debug(self, enable=True):
        """Enable or disable pipeline debugging at runtime"""
        self.pipeline_debug = enable
        if enable:
            self.log.info(f"Master({self.title}): Pipeline debugging enabled")
        else:
            self.log.info(f"Master({self.title}): Pipeline debugging disabled")

    def get_pipeline_debug_info(self):
        """Get detailed pipeline debug information"""
        return {
            'current_state': self.pipeline_state,
            'phase_timings': self.phase_timings.copy(),
            'phase_statistics': self.phase_statistics.copy(),
            'queue_length': len(self.transmit_queue),
            'sent_count': len(self.sent_queue),
            'debug_enabled': self.pipeline_debug
        }

    def __str__(self):
        """String representation with pipeline state"""
        base_str = f"GAXIMaster '{self.title}': {self.stats}"
        if self.pipeline_debug:
            base_str += f" [Pipeline: {self.pipeline_state}]"
        return base_str
