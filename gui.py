"""
gui.py

Tkinter GUI for the PME Driver Tester / Modbus Tool.
This file handles:
- Connection panel (IP, port, slave ID)
- Connect / Disconnect
- Test Read panel
- Data type selection:
    - INT16
    - UINT16
    - INT32
    - INT32_SWAP
    - FLOAT32_BEBE
    - FLOAT32_SWAP
    - FLOAT32_LELE
- Raw registers + decoded value
- Scaling panel:
    - Device scale factor
    - CT primary/secondary
    - VT primary/secondary
    - PME scale factor
    - Shows secondary, primary, PME-expected values
    - PME displayed value, difference, and percent error
- Polling panel:
    - Poll interval (ms)
    - Start / Stop polling
- Profiles panel:
    - Profile name + category
    - List profiles from ./profiles
    - Filter by category
    - Load profile (fills GUI fields) with validation
    - Save profile (writes JSON)
"""

import os
import json
import tkinter as tk
from tkinter import ttk
from core import ModbusCore


PROFILES_DIR = "profiles"
DEFAULT_CATEGORY = "Uncategorized"
VALID_DTYPES = [
    "INT16",
    "UINT16",
    "INT32",
    "INT32_SWAP",
    "FLOAT32_BEBE",
    "FLOAT32_SWAP",
    "FLOAT32_LELE",
]


class ModbusGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("PME Driver Tester - Modbus Tool")

        # Instantiate core
        self.core = ModbusCore()

        # Polling state
        self.polling = False
        self.poll_after_id = None

        # Profiles metadata: category -> [names]
        self._profiles_by_category = {}

        # Build UI
        self._build_main_layout()

        # Load initial profile list
        self._refresh_profile_list()

    # -------------------------
    # UI layout
    # -------------------------

    def _build_main_layout(self):
        """Create main frames and widgets."""
        main_frame = ttk.Frame(self.root, padding=10)
        main_frame.pack(fill="both", expand=True)

        # ---------------------------------------------------
        # Connection frame
        # ---------------------------------------------------
        conn_frame = ttk.LabelFrame(main_frame, text="Connection", padding=10)
        conn_frame.pack(fill="x", pady=(0, 10))

        # IP address
        ttk.Label(conn_frame, text="IP Address:").grid(row=0, column=0, sticky="w")
        self.ip_var = tk.StringVar(value="127.0.0.1")
        ip_entry = ttk.Entry(conn_frame, textvariable=self.ip_var, width=16)
        ip_entry.grid(row=0, column=1, padx=5, pady=2)

        # Port
        ttk.Label(conn_frame, text="Port:").grid(row=0, column=2, sticky="w")
        self.port_var = tk.StringVar(value="502")
        port_entry = ttk.Entry(conn_frame, textvariable=self.port_var, width=6)
        port_entry.grid(row=0, column=3, padx=5, pady=2)

        # Slave ID
        ttk.Label(conn_frame, text="Slave ID:").grid(row=0, column=4, sticky="w")
        self.slave_var = tk.StringVar(value="1")
        slave_entry = ttk.Entry(conn_frame, textvariable=self.slave_var, width=4)
        slave_entry.grid(row=0, column=5, padx=5, pady=2)

        # Buttons
        connect_button = ttk.Button(conn_frame, text="Connect", command=self.on_connect)
        connect_button.grid(row=0, column=6, padx=(10, 5), pady=2)

        disconnect_button = ttk.Button(conn_frame, text="Disconnect", command=self.on_disconnect)
        disconnect_button.grid(row=0, column=7, padx=5, pady=2)

        # ---------------------------------------------------
        # Test Read frame
        # ---------------------------------------------------
        read_frame = ttk.LabelFrame(main_frame, text="Test Read", padding=10)
        read_frame.pack(fill="x", pady=(0, 10))

        # Register address
        ttk.Label(read_frame, text="Register Address:").grid(row=0, column=0, sticky="w")
        self.test_address_var = tk.StringVar(value="0")
        test_addr_entry = ttk.Entry(read_frame, textvariable=self.test_address_var, width=10)
        test_addr_entry.grid(row=0, column=1, padx=5, pady=2)

        # Read button
        read_button = ttk.Button(read_frame, text="Read Register(s)", command=self.on_test_read)
        read_button.grid(row=0, column=2, padx=10, pady=2)

        # Raw registers display
        self.test_read_result = ttk.Label(read_frame, text="Raw Registers: ---")
        self.test_read_result.grid(row=1, column=0, columnspan=6, sticky="w", pady=(5, 0))

        # Decoded value display
        self.test_decoded_result = ttk.Label(read_frame, text="Decoded: ---")
        self.test_decoded_result.grid(row=2, column=0, columnspan=6, sticky="w", pady=(5, 0))

        # Data type dropdown
        ttk.Label(read_frame, text="Data Type:").grid(row=0, column=4, sticky="e")
        self.test_dtype_var = tk.StringVar(value="INT16")
        dtype_menu = ttk.Combobox(
            read_frame,
            textvariable=self.test_dtype_var,
            values=VALID_DTYPES,
            width=14,
            state="readonly",
        )
        dtype_menu.grid(row=0, column=5, padx=5)

        # ---------------------------------------------------
        # Scaling frame
        # ---------------------------------------------------
        scale_frame = ttk.LabelFrame(main_frame, text="Scaling", padding=10)
        scale_frame.pack(fill="x", pady=(0, 10))

        # Device scale factor
        ttk.Label(scale_frame, text="Device SF:").grid(row=0, column=0, sticky="w")
        self.device_sf_var = tk.StringVar(value="1.0")
        device_sf_entry = ttk.Entry(scale_frame, textvariable=self.device_sf_var, width=8)
        device_sf_entry.grid(row=0, column=1, padx=5, pady=2)

        # CT primary / secondary
        ttk.Label(scale_frame, text="CT Primary:").grid(row=0, column=2, sticky="w")
        self.ct_primary_var = tk.StringVar(value="0")
        ct_primary_entry = ttk.Entry(scale_frame, textvariable=self.ct_primary_var, width=8)
        ct_primary_entry.grid(row=0, column=3, padx=5, pady=2)

        ttk.Label(scale_frame, text="CT Secondary:").grid(row=0, column=4, sticky="w")
        self.ct_secondary_var = tk.StringVar(value="0")
        ct_secondary_entry = ttk.Entry(scale_frame, textvariable=self.ct_secondary_var, width=8)
        ct_secondary_entry.grid(row=0, column=5, padx=5, pady=2)

        # VT primary / secondary
        ttk.Label(scale_frame, text="VT Primary:").grid(row=1, column=0, sticky="w")
        self.vt_primary_var = tk.StringVar(value="0")
        vt_primary_entry = ttk.Entry(scale_frame, textvariable=self.vt_primary_var, width=8)
        vt_primary_entry.grid(row=1, column=1, padx=5, pady=2)

        ttk.Label(scale_frame, text="VT Secondary:").grid(row=1, column=2, sticky="w")
        self.vt_secondary_var = tk.StringVar(value="0")
        vt_secondary_entry = ttk.Entry(scale_frame, textvariable=self.vt_secondary_var, width=8)
        vt_secondary_entry.grid(row=1, column=3, padx=5, pady=2)

        # PME scale factor
        ttk.Label(scale_frame, text="PME SF:").grid(row=1, column=4, sticky="w")
        self.pme_sf_var = tk.StringVar(value="1.0")
        pme_sf_entry = ttk.Entry(scale_frame, textvariable=self.pme_sf_var, width=8)
        pme_sf_entry.grid(row=1, column=5, padx=5, pady=2)

        # PME displayed input
        ttk.Label(scale_frame, text="PME Displayed:").grid(row=2, column=0, sticky="w", pady=(5, 0))
        self.pme_displayed_var = tk.StringVar(value="")
        pme_displayed_entry = ttk.Entry(scale_frame, textvariable=self.pme_displayed_var, width=10)
        pme_displayed_entry.grid(row=2, column=1, padx=5, pady=(5, 0))

        # Scaling output labels
        self.scale_secondary_label = ttk.Label(scale_frame, text="Secondary (eng): ---")
        self.scale_secondary_label.grid(row=3, column=0, columnspan=3, sticky="w", pady=(5, 0))

        self.scale_ct_ratio_label = ttk.Label(scale_frame, text="CT Ratio: ---")
        self.scale_ct_ratio_label.grid(row=3, column=3, columnspan=3, sticky="w", pady=(5, 0))

        self.scale_vt_ratio_label = ttk.Label(scale_frame, text="VT Ratio: ---")
        self.scale_vt_ratio_label.grid(row=4, column=0, columnspan=3, sticky="w")

        self.scale_primary_label = ttk.Label(scale_frame, text="Primary (eng): ---")
        self.scale_primary_label.grid(row=4, column=3, columnspan=3, sticky="w")

        self.scale_pme_label = ttk.Label(scale_frame, text="PME Expected: ---")
        self.scale_pme_label.grid(row=5, column=0, columnspan=6, sticky="w", pady=(5, 0))

        # PME comparison output
        self.pme_diff_label = ttk.Label(scale_frame, text="Difference (disp - expected): ---")
        self.pme_diff_label.grid(row=6, column=0, columnspan=6, sticky="w")

        self.pme_error_label = ttk.Label(scale_frame, text="Error (% of expected): ---")
        self.pme_error_label.grid(row=7, column=0, columnspan=6, sticky="w", pady=(0, 5))

        # ---------------------------------------------------
        # Polling frame
        # ---------------------------------------------------
        poll_frame = ttk.LabelFrame(main_frame, text="Polling", padding=10)
        poll_frame.pack(fill="x", pady=(0, 10))

        ttk.Label(poll_frame, text="Interval (ms):").grid(row=0, column=0, sticky="w")
        self.poll_interval_var = tk.StringVar(value="1000")
        poll_interval_entry = ttk.Entry(poll_frame, textvariable=self.poll_interval_var, width=8)
        poll_interval_entry.grid(row=0, column=1, padx=5, pady=2)

        start_poll_button = ttk.Button(poll_frame, text="Start Polling", command=self.on_start_polling)
        start_poll_button.grid(row=0, column=2, padx=10, pady=2)

        stop_poll_button = ttk.Button(poll_frame, text="Stop Polling", command=self.on_stop_polling)
        stop_poll_button.grid(row=0, column=3, padx=5, pady=2)

        # ---------------------------------------------------
        # Profiles frame
        # ---------------------------------------------------
        prof_frame = ttk.LabelFrame(main_frame, text="Profiles", padding=10)
        prof_frame.pack(fill="x", pady=(0, 10))

        # Row 0: profile name + category + save
        ttk.Label(prof_frame, text="Profile Name:").grid(row=0, column=0, sticky="w")
        self.profile_name_var = tk.StringVar(value="")
        profile_name_entry = ttk.Entry(prof_frame, textvariable=self.profile_name_var, width=18)
        profile_name_entry.grid(row=0, column=1, padx=5, pady=2)

        ttk.Label(prof_frame, text="Category:").grid(row=0, column=2, sticky="w")
        self.profile_category_var = tk.StringVar(value="")
        profile_category_entry = ttk.Entry(prof_frame, textvariable=self.profile_category_var, width=14)
        profile_category_entry.grid(row=0, column=3, padx=5, pady=2)

        save_profile_button = ttk.Button(prof_frame, text="Save Profile", command=self.on_save_profile)
        save_profile_button.grid(row=0, column=4, padx=5, pady=2)

        # Row 1: category filter + list + load + refresh
        ttk.Label(prof_frame, text="Category Filter:").grid(row=1, column=0, sticky="w")
        self.category_filter_var = tk.StringVar(value="All")
        self.category_filter_combo = ttk.Combobox(
            prof_frame,
            textvariable=self.category_filter_var,
            values=["All"],
            width=18,
            state="readonly",
        )
        self.category_filter_combo.grid(row=1, column=1, padx=5, pady=2)
        self.category_filter_combo.bind("<<ComboboxSelected>>", self._on_category_filter_changed)

        ttk.Label(prof_frame, text="Profiles:").grid(row=1, column=2, sticky="w")
        self.profile_list_var = tk.StringVar(value="")
        self.profile_combo = ttk.Combobox(
            prof_frame,
            textvariable=self.profile_list_var,
            values=[],
            width=18,
            state="readonly",
        )
        self.profile_combo.grid(row=1, column=3, padx=5, pady=2)

        load_profile_button = ttk.Button(prof_frame, text="Load", command=self.on_load_profile)
        load_profile_button.grid(row=1, column=4, padx=5, pady=2)

        refresh_profile_button = ttk.Button(prof_frame, text="Refresh", command=self._refresh_profile_list)
        refresh_profile_button.grid(row=1, column=5, padx=5, pady=2)

        # ---------------------------------------------------
        # Status bar
        # ---------------------------------------------------
        status_frame = ttk.Frame(main_frame)
        status_frame.pack(fill="x")

        self.status_label = ttk.Label(status_frame, text="Not connected.", anchor="w")
        self.status_label.pack(fill="x")

    # -------------------------
    # Event handlers
    # -------------------------

    def on_connect(self):
        """Handle Connect button click."""
        ip = self.ip_var.get().strip()
        port_text = self.port_var.get().strip()
        slave_text = self.slave_var.get().strip()

        # Parse port
        try:
            port = int(port_text)
        except ValueError:
            self._set_status("Invalid port number.", error=True)
            return

        # Parse slave ID
        try:
            slave_id = int(slave_text)
        except ValueError:
            self._set_status("Invalid slave ID.", error=True)
            return

        # Store params
        self.core.set_connection_params(ip, port, slave_id)

        try:
            ok = self.core.connect()
        except Exception as exc:
            self._set_status(f"Error connecting: {exc}", error=True)
            return

        if ok:
            self._set_status(f"Connected to {ip}:{port} (Slave {slave_id}).")
        else:
            self._set_status("Connection failed.", error=True)

    def on_disconnect(self):
        """Handle Disconnect button click."""
        self.core.disconnect()
        self._stop_polling_internal()
        self._set_status("Disconnected.")

    def on_test_read(self):
        """
        Read register(s) depending on data type, then decode and apply scaling.

        - INT16 / UINT16: 1 register
        - INT32 / INT32_SWAP: 2 registers
        - FLOAT32_*: 2 registers
        """
        if not self.core.is_connected():
            self._set_status("Not connected.", error=True)
            return

        # Parse address
        addr_text = self.test_address_var.get().strip()
        try:
            addr = int(addr_text)
        except ValueError:
            self._set_status("Invalid register address.", error=True)
            return

        dtype = self.test_dtype_var.get()

        # Determine how many registers to read
        if dtype in ("INT16", "UINT16"):
            count = 1
        elif dtype in ("INT32", "INT32_SWAP", "FLOAT32_BEBE", "FLOAT32_SWAP", "FLOAT32_LELE"):
            count = 2
        else:
            self._set_status(f"Unknown data type: {dtype}", error=True)
            return

        # Try reading the required registers
        try:
            regs = self.core.read_holding_registers(addr, count)
        except Exception as exc:
            self._set_status(f"Read failed: {exc}", error=True)
            self._clear_scaling_outputs()
            return

        # Show raw registers list
        self.test_read_result.config(text=f"Raw Registers: {regs}")

        # Decode according to selected type
        decoded_value = None
        try:
            if dtype == "INT16":
                decoded_value = self.core.decode_int16(regs, 0)
            elif dtype == "UINT16":
                decoded_value = self.core.decode_uint16(regs, 0)
            elif dtype == "INT32":
                decoded_value = self.core.decode_int32(regs, 0, swapped=False)
            elif dtype == "INT32_SWAP":
                decoded_value = self.core.decode_int32(regs, 0, swapped=True)
            elif dtype == "FLOAT32_BEBE":
                decoded_value = self.core.decode_float32(regs, 0, fmt="BEBE")
            elif dtype == "FLOAT32_SWAP":
                decoded_value = self.core.decode_float32(regs, 0, fmt="SWAP")
            elif dtype == "FLOAT32_LELE":
                decoded_value = self.core.decode_float32(regs, 0, fmt="LELE")
        except Exception as exc:
            decoded_value = None
            self.test_decoded_result.config(text=f"Decoded: error ({exc})")
            self._set_status("Decode error.", error=True)
            self._clear_scaling_outputs()
            return

        # Show decoded
        self.test_decoded_result.config(text=f"Decoded: {decoded_value}")

        # Apply scaling
        self._apply_scaling_from_gui(decoded_value)

        self._set_status("Read & scaling successful.")

    # -------------------------
    # Polling handlers
    # -------------------------

    def on_start_polling(self):
        """Start periodic polling using the current settings."""
        if self.polling:
            self._set_status("Polling already running.")
            return

        # Validate interval
        interval_text = self.poll_interval_var.get().strip()
        try:
            interval_ms = int(interval_text)
        except ValueError:
            self._set_status("Invalid polling interval (must be integer ms).", error=True)
            return

        if interval_ms < 100:
            self._set_status("Polling interval too small (>= 100 ms).", error=True)
            return

        # Mark as polling and schedule first poll
        self.polling = True
        self._set_status(f"Polling started ({interval_ms} ms).")
        self._schedule_next_poll(interval_ms)

    def on_stop_polling(self):
        """Stop periodic polling (user action)."""
        self._stop_polling_internal()
        self._set_status("Polling stopped.")

    def _stop_polling_internal(self):
        """Internal helper to stop polling without updating status."""
        self.polling = False
        if self.poll_after_id is not None:
            try:
                self.root.after_cancel(self.poll_after_id)
            except Exception:
                pass
            self.poll_after_id = None

    def _schedule_next_poll(self, interval_ms: int):
        """Schedule the next poll if polling is still active."""
        if not self.polling:
            return
        self.poll_after_id = self.root.after(interval_ms, self._poll_once)

    def _poll_once(self):
        """Perform one polling cycle: read, decode, scale, then schedule next."""
        if not self.polling:
            return

        try:
            self.on_test_read()
        except Exception as exc:
            self._set_status(f"Polling error: {exc}", error=True)
            self._stop_polling_internal()
            return

        interval_text = self.poll_interval_var.get().strip()
        try:
            interval_ms = int(interval_text)
        except ValueError:
            interval_ms = 1000

        if interval_ms < 100:
            interval_ms = 100

        self._schedule_next_poll(interval_ms)

    # -------------------------
    # Scaling + PME comparison helpers
    # -------------------------

    def _parse_float(self, text: str, default: float) -> float:
        """Parse a float from text, return default if empty."""
        t = text.strip()
        if t == "":
            return default
        return float(t)

    def _apply_scaling_from_gui(self, decoded_value):
        """Read scaling inputs from GUI, call core.apply_scaling, update labels and PME comparison."""
        try:
            device_sf = self._parse_float(self.device_sf_var.get(), 1.0)
            ct_primary = self._parse_float(self.ct_primary_var.get(), 0.0)
            ct_secondary = self._parse_float(self.ct_secondary_var.get(), 0.0)
            vt_primary = self._parse_float(self.vt_primary_var.get(), 0.0)
            vt_secondary = self._parse_float(self.vt_secondary_var.get(), 0.0)
            pme_sf = self._parse_float(self.pme_sf_var.get(), 1.0)
        except ValueError:
            self._set_status("Invalid scaling number (check SF/CT/VT/PME fields).", error=True)
            self._clear_scaling_outputs()
            return

        try:
            result = self.core.apply_scaling(
                raw_value=decoded_value,
                device_sf=device_sf,
                ct_primary=ct_primary,
                ct_secondary=ct_secondary,
                vt_primary=vt_primary,
                vt_secondary=vt_secondary,
                pme_sf=pme_sf,
            )
        except Exception as exc:
            self._set_status(f"Scaling error: {exc}", error=True)
            self._clear_scaling_outputs()
            return

        self.scale_secondary_label.config(text=f"Secondary (eng): {result['eng_secondary']}")
        self.scale_ct_ratio_label.config(text=f"CT Ratio: {result['ct_ratio']}")
        self.scale_vt_ratio_label.config(text=f"VT Ratio: {result['vt_ratio']}")
        self.scale_primary_label.config(text=f"Primary (eng): {result['eng_primary']}")
        self.scale_pme_label.config(text=f"PME Expected: {result['pme_expected']}")

        self._update_pme_comparison(result["pme_expected"])

    def _update_pme_comparison(self, pme_expected: float):
        """Compare PME expected value with user-entered PME displayed value."""
        text = self.pme_displayed_var.get().strip()

        if text == "":
            self.pme_diff_label.config(text="Difference (disp - expected): ---")
            self.pme_error_label.config(text="Error (% of expected): ---")
            return

        try:
            pme_displayed = float(text)
        except ValueError:
            self._set_status("Invalid PME displayed value.", error=True)
            self.pme_diff_label.config(text="Difference (disp - expected): invalid")
            self.pme_error_label.config(text="Error (% of expected): invalid")
            return

        diff = pme_displayed - pme_expected

        if pme_expected != 0:
            error_pct = (diff / pme_expected) * 100.0
            error_text = f"{error_pct:.3f} %"
        else:
            error_text = "N/A (expected = 0)"

        self.pme_diff_label.config(text=f"Difference (disp - expected): {diff}")
        self.pme_error_label.config(text=f"Error (% of expected): {error_text}")

    def _clear_scaling_outputs(self):
        """Clear scaling output labels and PME comparison."""
        self.scale_secondary_label.config(text="Secondary (eng): ---")
        self.scale_ct_ratio_label.config(text="CT Ratio: ---")
        self.scale_vt_ratio_label.config(text="VT Ratio: ---")
        self.scale_primary_label.config(text="Primary (eng): ---")
        self.scale_pme_label.config(text="PME Expected: ---")
        self.pme_diff_label.config(text="Difference (disp - expected): ---")
        self.pme_error_label.config(text="Error (% of expected): ---")

    # -------------------------
    # Profile helpers
    # -------------------------

    def _ensure_profiles_dir(self):
        """Create profiles directory if it does not exist."""
        if not os.path.isdir(PROFILES_DIR):
            try:
                os.makedirs(PROFILES_DIR, exist_ok=True)
            except Exception as exc:
                self._set_status(f"Could not create profiles dir: {exc}", error=True)

    def _refresh_profile_list(self):
        """Refresh profiles and categories from JSON files."""
        self._ensure_profiles_dir()
        self._profiles_by_category = {}

        try:
            files = os.listdir(PROFILES_DIR)
        except FileNotFoundError:
            files = []

        for f in files:
            if not f.lower().endswith(".json"):
                continue
            name = os.path.splitext(f)[0]
            path = os.path.join(PROFILES_DIR, f)

            category = DEFAULT_CATEGORY
            try:
                with open(path, "r", encoding="utf-8") as pf:
                    data = json.load(pf)
                    cat_raw = str(data.get("category", "")).strip()
                    if cat_raw:
                        category = cat_raw
            except Exception:
                # If file can't be read, treat as Uncategorized
                category = DEFAULT_CATEGORY

            self._profiles_by_category.setdefault(category, []).append(name)

        # Sort profile names inside each category
        for cat in self._profiles_by_category:
            self._profiles_by_category[cat].sort()

        # Build category list: All + sorted categories
        categories = ["All"]
        categories.extend(sorted(self._profiles_by_category.keys()))
        current_cat = self.category_filter_var.get()
        if current_cat not in categories:
            current_cat = "All"
        self.category_filter_combo["values"] = categories
        self.category_filter_var.set(current_cat)

        # Update profiles combo based on current category filter
        self._update_profile_combo_for_category(current_cat)

    def _update_profile_combo_for_category(self, category: str):
        """Update profile combobox values based on given category."""
        if category == "All":
            # Flatten all categories
            names = []
            for cat_names in self._profiles_by_category.values():
                names.extend(cat_names)
            names = sorted(set(names))
        else:
            names = self._profiles_by_category.get(category, [])

        current_profile = self.profile_list_var.get()
        self.profile_combo["values"] = names
        if current_profile not in names:
            self.profile_list_var.set("")

    def _on_category_filter_changed(self, event=None):
        """Handle user changing category filter."""
        category = self.category_filter_var.get()
        self._update_profile_combo_for_category(category)
        self._set_status(f"Filter: {category}")

    def on_save_profile(self):
        """Save current GUI settings as a profile (JSON file)."""
        name = self.profile_name_var.get().strip()
        if not name:
            self._set_status("Enter a profile name first.", error=True)
            return

        category = self.profile_category_var.get().strip()
        if not category:
            category = DEFAULT_CATEGORY

        self._ensure_profiles_dir()
        path = os.path.join(PROFILES_DIR, f"{name}.json")

        profile = {
            "ip": self.ip_var.get().strip(),
            "port": self.port_var.get().strip(),
            "slave_id": self.slave_var.get().strip(),
            "address": self.test_address_var.get().strip(),
            "dtype": self.test_dtype_var.get().strip(),
            "device_sf": self.device_sf_var.get().strip(),
            "ct_primary": self.ct_primary_var.get().strip(),
            "ct_secondary": self.ct_secondary_var.get().strip(),
            "vt_primary": self.vt_primary_var.get().strip(),
            "vt_secondary": self.vt_secondary_var.get().strip(),
            "pme_sf": self.pme_sf_var.get().strip(),
            "pme_displayed": self.pme_displayed_var.get().strip(),
            "poll_interval": self.poll_interval_var.get().strip(),
            "category": category,
        }

        ok, msg = self._validate_profile_data(profile, for_save=True)
        if not ok:
            self._set_status(f"Cannot save profile: {msg}", error=True)
            return

        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(profile, f, indent=2)
        except Exception as exc:
            self._set_status(f"Error saving profile: {exc}", error=True)
            return

        self._set_status(f"Profile saved: {name} (Category: {category})")
        self._refresh_profile_list()
        self.profile_list_var.set(name)
        self.category_filter_var.set("All")

    def on_load_profile(self):
        """Load selected profile and apply settings to GUI, with validation."""
        name = self.profile_list_var.get().strip()
        if not name:
            self._set_status("Select a profile to load.", error=True)
            return

        path = os.path.join(PROFILES_DIR, f"{name}.json")
        if not os.path.isfile(path):
            self._set_status("Profile file not found.", error=True)
            return

        try:
            with open(path, "r", encoding="utf-8") as f:
                profile = json.load(f)
        except Exception as exc:
            self._set_status(f"Error loading profile: {exc}", error=True)
            return

        ok, msg = self._validate_profile_data(profile, for_save=False)
        if not ok:
            self._set_status(f"Invalid profile '{name}': {msg}", error=True)
            return

        self.ip_var.set(profile.get("ip", "127.0.0.1"))
        self.port_var.set(profile.get("port", "502"))
        self.slave_var.set(profile.get("slave_id", "1"))
        self.test_address_var.set(profile.get("address", "0"))
        self.test_dtype_var.set(profile.get("dtype", "INT16"))
        self.device_sf_var.set(profile.get("device_sf", "1.0"))
        self.ct_primary_var.set(profile.get("ct_primary", "0"))
        self.ct_secondary_var.set(profile.get("ct_secondary", "0"))
        self.vt_primary_var.set(profile.get("vt_primary", "0"))
        self.vt_secondary_var.set(profile.get("vt_secondary", "0"))
        self.pme_sf_var.set(profile.get("pme_sf", "1.0"))
        self.pme_displayed_var.set(profile.get("pme_displayed", ""))
        self.poll_interval_var.set(profile.get("poll_interval", "1000"))

        category = profile.get("category", DEFAULT_CATEGORY)
        self.profile_category_var.set(category)
        self.profile_name_var.set(name)

        self._set_status(f"Profile loaded: {name} (Category: {category})")

    def _validate_profile_data(self, data: dict, for_save: bool) -> tuple[bool, str]:
        """
        Basic validation for profile dictionaries.

        - Checks required keys exist
        - Checks dtype is one of VALID_DTYPES
        - Checks that port, slave_id, address, poll_interval are parseable as ints
        """
        required_keys = ["ip", "port", "slave_id", "address", "dtype"]
        for key in required_keys:
            if key not in data:
                return False, f"Missing key '{key}'"

        dtype = str(data.get("dtype", "")).strip()
        if dtype not in VALID_DTYPES:
            return False, f"Unsupported dtype '{dtype}'"

        int_fields = ["port", "slave_id", "address", "poll_interval"]
        for key in int_fields:
            val_str = str(data.get(key, "")).strip()
            if val_str == "":
                return False, f"Empty numeric field '{key}'"
            try:
                int(val_str)
            except ValueError:
                return False, f"Field '{key}' must be an integer"

        float_fields = ["device_sf", "ct_primary", "ct_secondary", "vt_primary", "vt_secondary", "pme_sf"]
        for key in float_fields:
            val_str = str(data.get(key, "")).strip()
            if val_str == "":
                if not for_save:
                    return False, f"Empty scaling field '{key}'"
                continue
            try:
                float(val_str)
            except ValueError:
                return False, f"Field '{key}' must be a number"

        pme_disp = str(data.get("pme_displayed", "")).strip()
        if pme_disp:
            try:
                float(pme_disp)
            except ValueError:
                return False, "PME displayed must be a number if provided"

        return True, "OK"

    # -------------------------
    # General helpers
    # -------------------------

    def _set_status(self, message: str, error: bool = False):
        """Update status bar message and color."""
        self.status_label.config(text=message)
        if error:
            self.status_label.config(foreground="red")
        else:
            self.status_label.config(foreground="black")


def main():
    root = tk.Tk()
    app = ModbusGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
