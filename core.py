"""
core.py

All non-GUI logic for the PME Driver Tester / Modbus Tool:
- Modbus TCP connection
- Register reading
- Decoding (INT16, UINT16, INT32, FLOAT32 with endianness)
- Scaling (device SF, CT/VT, PME scaling)
- (Later) Register profile save/load
"""

from typing import List, Optional, Dict, Any
from pymodbus.client import ModbusTcpClient
import struct


class ModbusCore:
    def __init__(self):
        # Connection parameters
        self.ip_address: str = ""
        self.port: int = 502
        self.slave_id: int = 1

        # Internal client object (None when not connected)
        self._client: Optional[ModbusTcpClient] = None

    # -------------------------
    # Connection management
    # -------------------------

    def set_connection_params(self, ip: str, port: int, slave_id: int):
        """Store connection parameters (does not connect yet)."""
        self.ip_address = ip
        self.port = port
        self.slave_id = slave_id

    def connect(self) -> bool:
        """Create a Modbus TCP client and attempt connection."""
        # Close any existing connection first
        self.disconnect()

        self._client = ModbusTcpClient(self.ip_address, port=self.port)
        ok = self._client.connect()
        return ok

    def disconnect(self):
        """Close Modbus TCP connection if open."""
        if self._client is not None:
            try:
                self._client.close()
            except Exception:
                # Ignore close errors for now
                pass
        self._client = None

    def is_connected(self) -> bool:
        """Return True if client exists and is connected."""
        return self._client is not None and self._client.connected

    # -------------------------
    # Basic register reading
    # -------------------------

    def read_holding_registers(self, address: int, count: int) -> List[int]:
        """
        Read Modbus holding registers.

        :param address: starting register address (0-based for now)
        :param count: number of registers to read
        :return: list of register values as ints
        :raises RuntimeError: if not connected or read fails
        """
        if not self.is_connected():
            raise RuntimeError("Not connected to Modbus server.")

        # unit is the slave ID
        response = self._client.read_holding_registers(address=address, count=count, unit=self.slave_id)

        if response is None:
            raise RuntimeError("No response from Modbus server (timeout or network issue).")

        if hasattr(response, "isError") and response.isError():
            # Convert pymodbus error to a readable message
            raise RuntimeError(f"Modbus error: {response}")

        # response.registers is a list of int values
        return list(response.registers)

    def read_single_register(self, address: int) -> int:
        """
        Read a single holding register and return the integer value.
        Used by the GUI for simple test reads.
        """
        regs = self.read_holding_registers(address, 1)
        return regs[0]

    # -------------------------
    # Decoding helpers
    # -------------------------

    def decode_int16(self, registers: List[int], index: int = 0) -> int:
        """
        Decode a single 16-bit signed integer (INT16) from registers[index].
        """
        if index < 0 or index >= len(registers):
            raise IndexError("INT16 decode index out of range.")
        value = registers[index] & 0xFFFF
        # Convert to signed 16-bit
        if value & 0x8000:
            value -= 0x10000
        return value

    def decode_uint16(self, registers: List[int], index: int = 0) -> int:
        """
        Decode a single 16-bit unsigned integer (UINT16) from registers[index].
        """
        if index < 0 or index >= len(registers):
            raise IndexError("UINT16 decode index out of range.")
        return registers[index] & 0xFFFF

    def decode_int32(self, registers: List[int], index: int = 0, swapped: bool = False) -> int:
        """
        Decode a 32-bit signed integer (INT32) from two registers.

        :param registers: list of 16-bit register values
        :param index: starting index of the first register
        :param swapped: if True, treat word order as swapped (low word first)
        """
        if index < 0 or index + 1 >= len(registers):
            raise IndexError("INT32 decode needs two registers starting at index.")

        if swapped:
            low_word = registers[index] & 0xFFFF
            high_word = registers[index + 1] & 0xFFFF
        else:
            high_word = registers[index] & 0xFFFF
            low_word = registers[index + 1] & 0xFFFF

        # Combine into 32-bit value
        value = (high_word << 16) | low_word

        # Convert to signed 32-bit
        if value & 0x80000000:
            value -= 0x100000000

        return value

    def decode_float32(self, registers: List[int], index: int = 0, fmt: str = "BEBE") -> float:
        """
        Decode a 32-bit float (FLOAT32) from two registers with endianness options.

        :param registers: list of 16-bit register values
        :param index: starting index of the first register
        :param fmt: "BEBE", "SWAP", or "LELE"
            - BEBE: Big-endian words, big-endian bytes (reg0 high word, reg1 low word)
            - SWAP: Word swap (reg1, reg0), bytes unchanged
            - LELE: Little-endian words and bytes (full reversal pattern)
        """
        if index < 0 or index + 1 >= len(registers):
            raise IndexError("FLOAT32 decode needs two registers starting at index.")

        r0 = registers[index] & 0xFFFF
        r1 = registers[index + 1] & 0xFFFF

        # Extract bytes
        r0_hi = (r0 >> 8) & 0xFF
        r0_lo = r0 & 0xFF
        r1_hi = (r1 >> 8) & 0xFF
        r1_lo = r1 & 0xFF

        fmt = fmt.upper()

        if fmt == "BEBE":
            # reg0 hi, reg0 lo, reg1 hi, reg1 lo
            bytes_seq = bytes([r0_hi, r0_lo, r1_hi, r1_lo])
        elif fmt == "SWAP":
            # word swap: reg1 hi, reg1 lo, reg0 hi, reg0 lo
            bytes_seq = bytes([r1_hi, r1_lo, r0_hi, r0_lo])
        elif fmt == "LELE":
            # little-endian words and bytes: reg1 lo, reg1 hi, reg0 lo, reg0 hi
            bytes_seq = bytes([r1_lo, r1_hi, r0_lo, r0_hi])
        else:
            raise ValueError(f"Unknown float32 format: {fmt}")

        # Interpret as big-endian float using the constructed byte order
        value = struct.unpack(">f", bytes_seq)[0]
        return value

    # -------------------------
    # Scaling helpers
    # -------------------------

    def apply_scaling(
        self,
        raw_value: float,
        device_sf: float = 1.0,
        ct_primary: float = 0.0,
        ct_secondary: float = 0.0,
        vt_primary: float = 0.0,
        vt_secondary: float = 0.0,
        pme_sf: float = 1.0,
    ) -> Dict[str, Any]:
        """
        Apply full scaling pipeline to a raw value.

        Stages:
        - raw: raw_value (as decoded from registers)
        - eng_secondary: raw_value * device_sf
        - ct_ratio: ct_primary / ct_secondary (or 1.0 if ct_secondary is 0 or not set)
        - vt_ratio: vt_primary / vt_secondary (or 1.0 if vt_secondary is 0 or not set)
        - eng_primary: eng_secondary * ct_ratio * vt_ratio
        - pme_expected: eng_primary * pme_sf

        Returns a dict with all stages so the GUI can display them.
        """

        # 1. Raw
        raw = float(raw_value)

        # 2. Device scaling
        eng_secondary = raw * float(device_sf)

        # 3. CT ratio
        ct_ratio = 1.0
        if ct_secondary not in (0, None):
            ct_ratio = float(ct_primary) / float(ct_secondary) if ct_primary not in (0, None) else 1.0

        # 4. VT ratio
        vt_ratio = 1.0
        if vt_secondary not in (0, None):
            vt_ratio = float(vt_primary) / float(vt_secondary) if vt_primary not in (0, None) else 1.0

        # 5. Primary engineering value
        eng_primary = eng_secondary * ct_ratio * vt_ratio

        # 6. PME expected value
        pme_expected = eng_primary * float(pme_sf)

        return {
            "raw": raw,
            "eng_secondary": eng_secondary,
            "ct_ratio": ct_ratio,
            "vt_ratio": vt_ratio,
            "eng_primary": eng_primary,
            "pme_expected": pme_expected,
        }

    # -------------------------
    # Temporary test helper
    # -------------------------

    def test_status(self) -> str:
        """
        Temporary function so GUI can confirm core is wired up.
        This does NOT perform a real Modbus read yet.
        """
        conn_state = "connected" if self.is_connected() else "not connected"
        return f"Core loaded. IP={self.ip_address}, Port={self.port}, Slave={self.slave_id}, State={conn_state}"
