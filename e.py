import array
import json
import math
import random
import sys
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Dict, List, Optional, Tuple

try:
    import pygame
except ImportError:
    print("pygame-ce is required: pip install pygame-ce")
    sys.exit(1)


# ==============================================================================
# CONSTANTS & COLOR PALETTE
# ==============================================================================
SCREEN_W = 1280
SCREEN_H = 720
FPS = 60
SAVE_FILENAME = "eclipse_concorde_save.json"

BG_DARK = (10, 13, 18)
PANEL_BG = (16, 22, 30)
PANEL_BG_ALT = (22, 30, 42)
PANEL_BORDER = (46, 64, 88)
TEXT_WHITE = (236, 242, 248)
TEXT_DIM = (130, 148, 172)
ACCENT_CYAN = (56, 232, 255)
ACCENT_AMBER = (255, 180, 50)
ACCENT_GREEN = (72, 228, 128)
ACCENT_RED = (255, 62, 74)
ACCENT_PURPLE = (185, 75, 255)
ACCENT_BLUE = (70, 140, 255)

# Exact 7 GDD Schematic Colors
SCHEM_WHITE = (242, 245, 250)      # Normal
SCHEM_YELLOW = (255, 226, 48)      # Minor damage
SCHEM_ORANGE = (255, 142, 32)      # Damaged
SCHEM_RED = (236, 48, 46)          # Severe
SCHEM_DARK_RED = (132, 16, 24)     # Critical
SCHEM_BLACK = (18, 18, 22)         # Part detached
SCHEM_PURPLE = (188, 52, 255)      # Critical overheating (Realism / IRL only)


class GameMode(Enum):
    ARCADE = "arcade"
    REALISM = "realism"
    IRL = "irl"


MODE_CONFIG = {
    GameMode.ARCADE: {
        "title": "ARCADE",
        "subtitle": "30-Minute Route",
        "duration_s": 30 * 60,
        "allow_pause": True,
        "allow_sim_rate": True,
        "overheat_detach": False,
        "fixed_aircraft": False,
        "instant_orders": True,
        "desc": "Simplified physics, instant orders (0s CD), no thermal detachment, pause OK.",
        "color": ACCENT_CYAN,
    },
    GameMode.REALISM: {
        "title": "REALISM",
        "subtitle": "60-Minute Route",
        "duration_s": 60 * 60,
        "allow_pause": True,
        "allow_sim_rate": True,
        "overheat_detach": True,
        "fixed_aircraft": False,
        "instant_orders": False,
        "desc": "Mach 2+ overheating, purple state, part detachment, radio latency, pause OK.",
        "color": ACCENT_AMBER,
    },
    GameMode.IRL: {
        "title": "IRL MODE (1973)",
        "subtitle": "74-Minute Non-Stop",
        "duration_s": 74 * 60,
        "allow_pause": False,
        "allow_sim_rate": False,
        "overheat_detach": True,
        "fixed_aircraft": True,
        "instant_orders": False,
        "desc": "1:1 1973 record flight. Fixed mid-tier aircraft, Realism rules, NO PAUSE.",
        "color": ACCENT_PURPLE,
    },
}


# ==============================================================================
# 13 PROGRESSION TREES & 12 MODULES (GDD)
# ==============================================================================
@dataclass(frozen=True)
class TreeDef:
    key: str
    name: str
    max_level: int
    base_cost: int
    cost_growth: float
    summary: str


PROGRESSION_TREES: List[TreeDef] = [
    TreeDef("internet", "Internet (Radio Link)", 50, 1200, 1.08, "Reduces radio lag (Realism/IRL) & boosts downlink"),
    TreeDef("data_unit", "Data Collection Unit", 65, 1400, 1.07, "Increases eclipse GB capture & lens resilience"),
    TreeDef("fuse_dur", "Fuselage Durability", 50, 1500, 1.08, "Airframe structural HP & wear shield"),
    TreeDef("fuse_aero", "Fuselage Aerodynamics", 45, 1600, 1.085, "Reduces supersonic body drag"),
    TreeDef("nose_dur", "Nose Durability", 40, 1500, 1.09, "Increases Mach 2+ nose thermal limit"),
    TreeDef("nose_aero", "Nose Aerodynamics", 35, 1600, 1.095, "Cuts wave drag & nose friction heat"),
    TreeDef("wing_dur", "Wings Durability", 60, 1400, 1.075, "Wing/elevon HP & turbulence resistance"),
    TreeDef("wing_aero", "Wings Aerodynamics", 55, 1500, 1.08, "Improves high-altitude lift & climb rate"),
    TreeDef("vstab_dur", "Vert. Stabilizer Durability", 45, 1300, 1.08, "Tail fin HP & shear load resilience"),
    TreeDef("vstab_aero", "Vert. Stabilizer Aero", 30, 1400, 1.09, "Reduces yaw drag & oscillation"),
    TreeDef("cockpit_prot", "Cockpit Protection", 30, 1700, 1.095, "Shields crew & cockpit from thermal bleed"),
    TreeDef("cockpit_aero", "Cockpit Aerodynamics", 45, 1400, 1.08, "Reduces canopy wave drag & wear"),
    TreeDef("cockpit_dur", "Cockpit Durability", 35, 1600, 1.09, "Increases critical survival HP"),
]


@dataclass(frozen=True)
class ModuleDef:
    key: str
    name: str
    cost: int
    desc: str


MODULES: List[ModuleDef] = [
    ModuleDef("droop_nose", "Droop Nose", 6000, "Auto-lowers nose <M0.85 & on landing; safe climb & approach."),
    ModuleDef("corona_filter", "Coronal Polarization Filter", 12000, "Passive: +45% GB eclipse science rate inside shadow."),
    ModuleDef("jato", "Solid-Fuel Boosters (JATO)", 16000, "Active [SPACE]: 3 rocket charges for +0.80 Mach surge."),
    ModuleDef("auto_shutters", "Automatic Telescope Shutters", 20000, "Auto-opens optics in umbra & shuts cleanly in sunlight."),
    ModuleDef("autopilot", "Stabilization Autopilot", 26000, "Auto-stabilizes turbulence & counters lost-elevon drift."),
    ModuleDef("water_inj", "Water Injection into Engines", 34000, "Active [H]: +18% thrust while cooling both nacelles."),
    ModuleDef("vortex_radar", "Vortex Radar", 40000, "Shows incoming Clear Air Turbulence pockets on viewport."),
    ModuleDef("redundant_hyd", "Redundant Hydraulic System", 48000, "Protects controls & halves lost-elevon authority penalty."),
    ModuleDef("vg_wings", "Variable-Sweep Wings", 58000, "Auto-sweeps above M1.35, cutting drag & wing heat 26%."),
    ModuleDef("cryo_cool", "Cryogenic Skin Cooling", 70000, "Active [C]: LN2 chiller rapidly cools Nose, Wings & Body."),
    ModuleDef("downlink", "Real-Time Data Downlink", 85000, "Auto-streams collected GB to base (100% crash-proof)."),
    ModuleDef("black_box", "Jettisonable Capsule (Black Box)", 105000, "Auto-ejects on fatal crash, halving lost data (-25% net)."),
]

MODULE_MAP: Dict[str, ModuleDef] = {m.key: m for m in MODULES}

IRL_FIXED_TREES: Dict[str, int] = {
    "internet": 30, "data_unit": 42, "fuse_dur": 34, "fuse_aero": 32,
    "nose_dur": 28, "nose_aero": 25, "wing_dur": 40, "wing_aero": 38,
    "vstab_dur": 30, "vstab_aero": 22, "cockpit_prot": 22, "cockpit_aero": 30, "cockpit_dur": 24,
}
IRL_FIXED_MODULES = {
    "droop_nose", "corona_filter", "autopilot", "redundant_hyd",
    "vortex_radar", "water_inj", "downlink", "black_box",
}


def clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else (hi if v > hi else v)


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * clamp(t, 0.0, 1.0)


def lerp_color(c1: Tuple[int, int, int], c2: Tuple[int, int, int], t: float) -> Tuple[int, int, int]:
    t = clamp(t, 0.0, 1.0)
    return (
        int(clamp(c1[0] + (c2[0] - c1[0]) * t, 0, 255)),
        int(clamp(c1[1] + (c2[1] - c1[1]) * t, 0, 255)),
        int(clamp(c1[2] + (c2[2] - c1[2]) * t, 0, 255)),
    )


def tree_upgrade_cost(tree: TreeDef, current_level: int) -> int:
    return int(round(tree.base_cost * (tree.cost_growth ** current_level) / 50.0) * 50)


def fmt_time(seconds: float) -> str:
    s = max(0, int(seconds))
    m, sec = divmod(s, 60)
    return f"{m:02d}:{sec:02d}"


def fmt_money(amount: float) -> str:
    return f"${int(round(amount)):,}"


# ==============================================================================
# SAVE / PERSISTENCE
# ==============================================================================
class SaveData:
    def __init__(self) -> None:
        self.cash: int = 3000
        self.unsold_gb: float = 0.0
        self.trees: Dict[str, int] = {t.key: 0 for t in PROGRESSION_TREES}
        self.modules: List[str] = []
        self.best_time: Dict[str, float] = {m.value: 0.0 for m in GameMode}
        self.completed_modes: List[str] = []
        self.audio_enabled: bool = True
        self.save_path = self._resolve_save_path()
        self.load()

    def _resolve_save_path(self) -> Path:
        try:
            return Path(__file__).resolve().parent / SAVE_FILENAME
        except Exception:
            return Path.home() / SAVE_FILENAME

    def total_tree_levels(self) -> int:
        return sum(self.trees.get(t.key, 0) for t in PROGRESSION_TREES)

    def max_tree_levels(self) -> int:
        return sum(t.max_level for t in PROGRESSION_TREES)

    def reset(self) -> None:
        self.cash = 3000
        self.unsold_gb = 0.0
        self.trees = {t.key: 0 for t in PROGRESSION_TREES}
        self.modules = []
        self.best_time = {m.value: 0.0 for m in GameMode}
        self.completed_modes = []
        self.save()

    def load(self) -> None:
        if not self.save_path.exists():
            return
        try:
            raw = json.loads(self.save_path.read_text(encoding="utf-8"))
            self.cash = int(raw.get("cash", 3000))
            self.unsold_gb = float(raw.get("unsold_gb", 0.0))
            saved_trees = raw.get("trees", {})
            for t in PROGRESSION_TREES:
                self.trees[t.key] = int(clamp(saved_trees.get(t.key, 0), 0, t.max_level))
            self.modules = [m for m in raw.get("modules", []) if m in MODULE_MAP]
            bt = raw.get("best_time", {})
            for m in GameMode:
                self.best_time[m.value] = float(bt.get(m.value, 0.0))
            self.completed_modes = list(raw.get("completed_modes", []))
            self.audio_enabled = bool(raw.get("audio_enabled", True))
        except Exception:
            pass

    def save(self) -> None:
        payload = {
            "cash": self.cash,
            "unsold_gb": round(self.unsold_gb, 3),
            "trees": self.trees,
            "modules": self.modules,
            "best_time": self.best_time,
            "completed_modes": self.completed_modes,
            "audio_enabled": self.audio_enabled,
        }
        try:
            self.save_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        except Exception:
            pass


# ==============================================================================
# PROCEDURAL HARDTEKK & RADIO AUDIO ENGINE
# ==============================================================================
class SoundEngine:
    def __init__(self, enabled: bool = True) -> None:
        self.available = False
        self.enabled = enabled
        self.bpm = 162.0
        self.step_accum = 0.0
        self.step_idx = 0
        self.beat_pulse = 0.0
        self.spectrum = [0.0] * 14
        self.sounds: Dict[str, pygame.mixer.Sound] = {}

        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=512)
            pygame.mixer.set_num_channels(16)
            self._build_all_sounds()
            self.available = True
        except Exception:
            self.available = False

    def _make_sound(self, mono_samples: List[float], volume: float = 0.5) -> pygame.mixer.Sound:
        buf = array.array("h")
        for s in mono_samples:
            v = int(clamp(s * 32767.0 * volume, -32767, 32767))
            buf.append(v)
            buf.append(v)
        return pygame.mixer.Sound(buffer=buf.tobytes())

    def _build_all_sounds(self) -> None:
        sr = 44100
        rng = random.Random(1973)

        kick_n = int(sr * 0.21)
        kick_s, phase = [], 0.0
        for i in range(kick_n):
            t = i / sr
            freq = 44.0 + 175.0 * math.exp(-t * 32.0)
            phase += 2.0 * math.pi * freq / sr
            env = math.exp(-t * 11.5)
            click = math.exp(-t * 140.0) * 0.8
            raw = math.tanh((math.sin(phase) * 2.9 + click) * env)
            kick_s.append(raw * min(1.0, (kick_n - i) / 300.0))
        self.sounds["kick"] = self._make_sound(kick_s, 0.40)

        bass_n = int(sr * 0.14)
        bass_s = []
        for i in range(bass_n):
            t = i / sr
            saw = ((t * 55.0) % 1.0) * 2.0 - 1.0
            sub = math.sin(2.0 * math.pi * 55.0 * t)
            env = math.sin(min(1.0, t / 0.015) * math.pi * 0.5) * math.exp(-t * 12.0)
            bass_s.append(math.tanh((saw * 0.65 + sub * 0.9) * 1.8) * env)
        self.sounds["bass"] = self._make_sound(bass_s, 0.26)

        hat_n = int(sr * 0.045)
        hat_s = [
            (rng.uniform(-1.0, 1.0) * 0.6 + math.sin(2 * math.pi * 6400 * (i / sr)) * 0.35) * math.exp(-(i / sr) * 68.0)
            for i in range(hat_n)
        ]
        self.sounds["hat"] = self._make_sound(hat_s, 0.16)

        for name, freq in [("stab_a", 220.0), ("stab_c", 261.63), ("stab_e", 329.63), ("stab_f", 349.23)]:
            sn = int(sr * 0.12)
            ss = [
                math.tanh((((i / sr * freq) % 1.0) * 2.0 - 1.0 + ((i / sr * freq * 1.007) % 1.0) * 2.0 - 1.0) * 1.1)
                * math.exp(-(i / sr) * 18.0)
                for i in range(sn)
            ]
            self.sounds[name] = self._make_sound(ss, 0.15)

        self.sounds["radio_tx"] = self._make_sound(
            [(math.sin(2 * math.pi * 1350 * (i / sr)) * 0.7 if i / sr < 0.045 else rng.uniform(-0.2, 0.2)) * math.exp(-max(0.0, i / sr - 0.04) * 40.0)
             for i in range(int(sr * 0.08))], 0.24
        )
        self.sounds["radio_ack"] = self._make_sound(
            [math.sin(2 * math.pi * (920 if i / sr < 0.05 else 1180) * (i / sr)) * 0.7 * math.exp(-(i / sr) * 14.0)
             for i in range(int(sr * 0.10))], 0.22
        )
        self.sounds["alarm"] = self._make_sound(
            [math.tanh(math.sin(2 * math.pi * (880 if (i // 2200) % 2 == 0 else 660) * (i / sr)) * 1.5) * math.exp(-(i / sr) * 4.0)
             for i in range(int(sr * 0.20))], 0.24
        )
        self.sounds["detach"] = self._make_sound(
            [math.tanh((math.sin(2 * math.pi * (95 * math.exp(-(i / sr) * 8.0)) * (i / sr)) * 1.4 + rng.uniform(-1, 1) * math.exp(-(i / sr) * 9.0))) * math.exp(-(i / sr) * 5.0)
             for i in range(int(sr * 0.34))], 0.36
        )
        self.sounds["jato"] = self._make_sound(
            [math.tanh((rng.uniform(-1, 1) * 0.8 + math.sin(2 * math.pi * (140 + 90 * (i / sr)) * (i / sr)) * 0.6) * 1.4) * min(1.0, (i / sr) / 0.04) * math.exp(-(i / sr) * 3.0)
             for i in range(int(sr * 0.42))], 0.32
        )

    def play_sfx(self, key: str) -> None:
        if self.available and self.enabled and key in self.sounds:
            self.sounds[key].play()

    def toggle(self) -> bool:
        self.enabled = not self.enabled
        return self.enabled

    def update(self, dt: float, intensity: float = 0.5, active_flight: bool = False) -> None:
        target_bpm = 158.0 + 16.0 * clamp(intensity, 0.0, 1.0)
        self.bpm = lerp(self.bpm, target_bpm, min(1.0, dt * 2.5))
        step_dur = 60.0 / self.bpm / 4.0

        self.beat_pulse = max(0.0, self.beat_pulse - dt * 4.5)
        for i in range(len(self.spectrum)):
            self.spectrum[i] = max(0.05, self.spectrum[i] - dt * 2.8)

        self.step_accum += dt
        while self.step_accum >= step_dur:
            self.step_accum -= step_dur
            s = self.step_idx % 16
            self.step_idx = (self.step_idx + 1) % 64

            is_kick = (s % 4 == 0) or (intensity > 0.72 and s == 14)
            is_bass = (s in (2, 6, 10, 14))
            is_hat = (s % 2 == 1)
            stab_map = {0: "stab_a", 3: "stab_c", 6: "stab_a", 10: "stab_e", 11: "stab_f", 13: "stab_e"}
            stab_key = stab_map.get(s) if (active_flight and intensity > 0.35) or (s in (0, 6, 10)) else None

            if is_kick:
                self.beat_pulse = 1.0
                for b in range(4):
                    self.spectrum[b] = clamp(0.85 + 0.15 * intensity, 0.0, 1.0)
                if self.available and self.enabled:
                    self.sounds["kick"].play()
            if is_bass:
                for b in range(3, 7):
                    self.spectrum[b] = max(self.spectrum[b], 0.65)
                if self.available and self.enabled:
                    self.sounds["bass"].play()
            if is_hat:
                for b in range(10, 14):
                    self.spectrum[b] = max(self.spectrum[b], 0.55)
                if self.available and self.enabled:
                    self.sounds["hat"].play()
            if stab_key:
                for b in range(6, 11):
                    self.spectrum[b] = max(self.spectrum[b], 0.72)
                if self.available and self.enabled:
                    self.sounds[stab_key].play()


# ==============================================================================
# AIRCRAFT SIMULATION & PHYSICS
# ==============================================================================
@dataclass
class PartState:
    key: str
    label: str
    hp: float
    max_hp: float
    temp: float = -40.0
    crit_temp: float = 127.0
    detachable: bool = True
    detached: bool = False
    overheated_purple: bool = False
    detach_grace: float = 0.0

    @property
    def hp_ratio(self) -> float:
        return 0.0 if self.max_hp <= 0 else clamp(self.hp / self.max_hp, 0.0, 1.0)

    def schematic_color(self, realism_mode: bool) -> Tuple[int, int, int]:
        if self.detached:
            return SCHEM_BLACK
        if realism_mode and self.overheated_purple:
            return SCHEM_PURPLE
        r = self.hp_ratio
        if r > 0.80:
            return SCHEM_WHITE
        if r > 0.60:
            return SCHEM_YELLOW
        if r > 0.40:
            return SCHEM_ORANGE
        if r > 0.20:
            return SCHEM_RED
        return SCHEM_DARK_RED


@dataclass
class DetachedPart:
    label: str
    x: float
    y: float
    vx: float
    vy: float
    angle: float
    ang_vel: float
    color: Tuple[int, int, int]
    life: float = 4.5


@dataclass
class Particle:
    x: float
    y: float
    vx: float
    vy: float
    life: float
    max_life: float
    size: float
    color: Tuple[int, int, int]
    kind: str = "smoke"


@dataclass
class TurbulenceCell:
    x_rel: float
    alt_ft: float
    height_ft: float
    width_km: float
    intensity: float


@dataclass
class RadioOrder:
    action: str
    label: str
    total_delay: float
    remaining: float
    payload: float = 0.0


@dataclass
class FlightDebrief:
    mode: GameMode
    outcome: str
    reason: str
    duration_s: float
    raw_gb: float
    secured_downlink_gb: float
    retained_gb: float
    lost_gb: float
    black_box_saved_gb: float
    bonus_cash: int
    new_record: bool


class ConcordeSim:
    def __init__(self, mode: GameMode, save: SaveData, sound: SoundEngine) -> None:
        self.mode = mode
        self.cfg = MODE_CONFIG[mode]
        self.save = save
        self.sound = sound
        self.realism_mode: bool = bool(self.cfg["overheat_detach"])
        self.fixed_mode: bool = bool(self.cfg["fixed_aircraft"])
        self.instant_orders: bool = bool(self.cfg["instant_orders"])

        self.trees: Dict[str, int] = dict(IRL_FIXED_TREES) if self.fixed_mode else dict(save.trees)
        self.modules = set(IRL_FIXED_MODULES) if self.fixed_mode else set(save.modules)

        self.duration_s: float = float(self.cfg["duration_s"])
        self.elapsed_s: float = 0.0
        self.sim_rate: int = 1
        self.paused: bool = False
        self.ended: bool = False
        self.debrief: Optional[FlightDebrief] = None

        self.altitude_ft: float = 44000.0
        self.target_alt_ft: float = 54000.0
        self.vert_speed_fps: float = 0.0
        self.pitch_deg: float = 1.5
        self.throttle: float = 0.94
        self.mach: float = 1.45
        self.umbra_mach: float = 1.88
        self.shadow_offset_km: float = 0.0
        self.distance_km: float = 0.0
        self.shake_intensity: float = 0.0

        # Active & Automatic System States
        self.shutters_open: bool = True
        self.cryo_on: bool = False
        self.cryo_tank: float = 100.0
        self.water_inj_on: bool = False
        self.water_tank: float = 100.0
        self.jato_charges: int = 3 if "jato" in self.modules else 0
        self.jato_burn_s: float = 0.0
        self.black_box_ejected: bool = False
        self.landing_ordered: bool = False
        self.landing_timer: float = 0.0

        self.onboard_gb: float = 0.0
        self.downlinked_gb: float = 0.0
        self.current_gb_per_min: float = 0.0
        self.data_unit_health: float = 100.0

        # Radio Latency (0.0s in Arcade Mode!)
        net_lv = self.trees["internet"]
        self.radio_latency: float = 0.0 if self.instant_orders else max(0.15, 2.80 * (1.0 - (net_lv / 50.0) * 0.94))
        self.order_queue: List[RadioOrder] = []
        self.radio_log: List[Tuple[str, str, Tuple[int, int, int]]] = []
        self.alert_banner: str = ""
        self.alert_timer: float = 0.0
        self.alarm_cd: float = 0.0

        self.turbulence_cells: List[TurbulenceCell] = []
        self.turb_spawn_cd: float = 4.0
        self.in_turbulence: float = 0.0
        self.particles: List[Particle] = []
        self.detached_parts: List[DetachedPart] = []
        self.stars = [(random.Random(i * 37).random(), random.Random(i * 71).random(), random.Random(i * 13).randint(1, 2)) for i in range(95)]
        self.parts: Dict[str, PartState] = self._build_parts()

        lag_txt = "INSTANT (0s)" if self.instant_orders else f"{self.radio_latency:.2f}s LAG"
        self._push_log("BASE", f"{self.cfg['title']} started — Radio {lag_txt}.", ACCENT_CYAN)
        self._push_log("CREW", "Capt. Turcat: Concorde 001 climbing into eclipse umbra.", ACCENT_GREEN)

    @property
    def autopilot_on(self) -> bool:
        return "autopilot" in self.modules

    @property
    def vg_sweep_on(self) -> bool:
        return "vg_wings" in self.modules and self.mach > 1.35

    @property
    def droop_nose(self) -> bool:
        return "droop_nose" in self.modules and (self.landing_ordered or self.mach < 0.85)

    def _build_parts(self) -> Dict[str, PartState]:
        fd, nd, wd = self.trees["fuse_dur"], self.trees["nose_dur"], self.trees["wing_dur"]
        vd, cd, cp = self.trees["vstab_dur"], self.trees["cockpit_dur"], self.trees["cockpit_prot"]
        nose_crit = 127.0 + nd * 1.45
        wing_crit = 124.0 + wd * 0.95
        return {
            "nose": PartState("nose", "Nose", 100.0 + nd * 4.5, 100.0 + nd * 4.5, -30.0, nose_crit, True),
            "cockpit": PartState("cockpit", "Cockpit", 110.0 + cd * 5.0 + cp * 2.5, 110.0 + cd * 5.0 + cp * 2.5, -35.0, 125.0 + cp * 1.65, False),
            "fuselage": PartState("fuselage", "Fuselage", 150.0 + fd * 6.5, 150.0 + fd * 6.5, -35.0, 132.0 + fd * 1.05, False),
            "wing_l": PartState("wing_l", "L-Wing", 125.0 + wd * 5.0, 125.0 + wd * 5.0, -35.0, wing_crit, False),
            "wing_r": PartState("wing_r", "R-Wing", 125.0 + wd * 5.0, 125.0 + wd * 5.0, -35.0, wing_crit, False),
            "elevon_l": PartState("elevon_l", "L-Elevon", 85.0 + wd * 3.2, 85.0 + wd * 3.2, -35.0, wing_crit - 4.0, True),
            "elevon_r": PartState("elevon_r", "R-Elevon", 85.0 + wd * 3.2, 85.0 + wd * 3.2, -35.0, wing_crit - 4.0, True),
            "vert_stab": PartState("vert_stab", "Tail Fin", 95.0 + vd * 4.2, 95.0 + vd * 4.2, -35.0, 126.0 + vd * 1.15, True),
            "nacelle_l": PartState("nacelle_l", "Port Eng", 105.0 + fd * 3.6 + wd * 1.4, 105.0 + fd * 3.6 + wd * 1.4, -10.0, 142.0 + fd * 0.85, True),
            "nacelle_r": PartState("nacelle_r", "Stbd Eng", 105.0 + fd * 3.6 + wd * 1.4, 105.0 + fd * 3.6 + wd * 1.4, -10.0, 142.0 + fd * 0.85, True),
        }

    def _push_log(self, sender: str, msg: str, color: Tuple[int, int, int] = TEXT_WHITE) -> None:
        self.radio_log.append((f"[{fmt_time(self.elapsed_s)}] {sender}", msg, color))
        if len(self.radio_log) > 16:
            self.radio_log.pop(0)

    def set_alert(self, msg: str, dur: float = 2.6) -> None:
        self.alert_banner = msg
        self.alert_timer = dur

    def issue_order(self, action: str, label: str, payload: float = 0.0) -> None:
        if self.ended:
            return
        if action == "land" and self.landing_ordered:
            return

        order = RadioOrder(action, label, self.radio_latency, self.radio_latency, payload)
        # Arcade Mode: zero cooldown / instant execution
        if self.instant_orders or self.radio_latency <= 0.0:
            self._execute_order(order, quiet_log=action in ("throttle_set", "alt_set"))
            return

        # Realism / IRL: replace pending same-target slider order cleanly, otherwise queue
        if action in ("throttle_set", "alt_set"):
            self.order_queue = [o for o in self.order_queue if o.action != action]
        elif action not in ("throttle_delta", "alt_delta") and any(o.action == action for o in self.order_queue):
            return
        self.order_queue.append(order)
        self.sound.play_sfx("radio_tx")

    def _execute_order(self, order: RadioOrder, quiet_log: bool = False) -> None:
        if not quiet_log:
            self.sound.play_sfx("radio_ack")
        act = order.action
        if act == "throttle_set":
            self.throttle = clamp(order.payload, 0.25, 1.35)
            if not quiet_log:
                self._push_log("ENG", f"Throttle -> {int(self.throttle * 100)}%.", TEXT_WHITE)
        elif act == "throttle_delta":
            self.throttle = clamp(self.throttle + order.payload, 0.25, 1.35)
            self._push_log("ENG", f"Throttle -> {int(self.throttle * 100)}%.", TEXT_WHITE)
        elif act == "alt_set":
            self.target_alt_ft = clamp(order.payload, 6000.0, 66000.0)
            if not quiet_log:
                self._push_log("PLT", f"Target Alt -> {int(self.target_alt_ft):,} ft.", TEXT_WHITE)
        elif act == "alt_delta":
            self.target_alt_ft = clamp(self.target_alt_ft + order.payload, 6000.0, 66000.0)
            self._push_log("PLT", f"Target Alt -> {int(self.target_alt_ft):,} ft.", TEXT_WHITE)
        elif act == "shutters":
            self.shutters_open = not self.shutters_open
            self._push_log("OBS", "Optics OPEN." if self.shutters_open else "Optics CLOSED.", ACCENT_CYAN)
        elif act == "cryo":
            if "cryo_cool" in self.modules and self.cryo_tank > 1.0:
                self.cryo_on = not self.cryo_on
                self._push_log("ENG", "Cryo skin chiller ON." if self.cryo_on else "Cryo chiller OFF.", ACCENT_CYAN)
        elif act == "water_inj":
            if "water_inj" in self.modules and self.water_tank > 1.0:
                self.water_inj_on = not self.water_inj_on
                self._push_log("ENG", "H2O engine injection ON." if self.water_inj_on else "H2O injection OFF.", ACCENT_BLUE)
        elif act == "jato":
            if "jato" in self.modules and self.jato_charges > 0 and self.jato_burn_s <= 0.1:
                self.jato_charges -= 1
                self.jato_burn_s = 6.0
                self.sound.play_sfx("jato")
                self._push_log("ENG", f"JATO FIRED! ({self.jato_charges} left)", ACCENT_AMBER)
        elif act == "land":
            self.landing_ordered = True
            self.landing_timer = 3.2
            self._push_log("PLT", "Landing order confirmed! Diving for safe touchdown.", ACCENT_GREEN)

    def shadow_zone(self) -> str:
        d = abs(self.shadow_offset_km)
        if d <= 12.0:
            return "TOTALITY"
        if d <= 34.0:
            return "PENUMBRA"
        return "SUNLIGHT"

    def aircraft_screen_pos(self, vx: int, vy: int, vw: int, vh: int) -> Tuple[float, float]:
        alt_t = clamp(self.altitude_ft / 66000.0, 0.0, 1.0)
        py = vy + vh * (0.86 - alt_t * 0.64)
        px = vx + vw * 0.42 + clamp(self.shadow_offset_km * 1.4, -70.0, 70.0)
        return px, py

    def update(self, raw_dt: float) -> None:
        if self.ended or self.paused:
            return

        dt = raw_dt * (self.sim_rate if self.cfg["allow_sim_rate"] else 1)
        if dt <= 0:
            return

        self.elapsed_s += dt
        if self.alert_timer > 0:
            self.alert_timer = max(0.0, self.alert_timer - raw_dt)
        if self.alarm_cd > 0:
            self.alarm_cd = max(0.0, self.alarm_cd - raw_dt)

        # Radio Order Queue
        if self.order_queue:
            done = []
            for o in self.order_queue:
                o.remaining -= dt
                if o.remaining <= 0:
                    done.append(o)
            if done:
                self.order_queue = [o for o in self.order_queue if o.remaining > 0]
                for o in done:
                    self._execute_order(o)

        if self.landing_ordered:
            self.throttle = lerp(self.throttle, 0.30, min(1.0, dt * 1.8))
            self.target_alt_ft = max(1000.0, self.altitude_ft - 9500.0 * dt)
            self.landing_timer -= dt
            if self.landing_timer <= 0:
                self._finish_flight("LANDED", "Clean diversion touchdown. 100% collected data preserved.")
                return

        if self.elapsed_s >= self.duration_s:
            self._finish_flight("COMPLETED", f"Full {int(self.duration_s // 60)}-minute eclipse route completed!")
            return

        # Automatic Telescope Shutters module
        zone = self.shadow_zone()
        if "auto_shutters" in self.modules:
            if zone == "SUNLIGHT":
                self.shutters_open = False
            elif zone == "TOTALITY" and not self.landing_ordered:
                self.shutters_open = True

        progress = clamp(self.elapsed_s / self.duration_s, 0.0, 1.0)
        self.umbra_mach = 1.85 + 0.25 * math.sin(progress * math.pi * 1.35) + 0.05 * math.cos(self.elapsed_s * 0.03)

        nac_l = not self.parts["nacelle_l"].detached
        nac_r = not self.parts["nacelle_r"].detached
        engine_factor = (0.5 if nac_l else 0.0) + (0.5 if nac_r else 0.0)

        rho = math.exp(-self.altitude_ft / 23500.0)
        high_alt_loss = 1.0 if self.altitude_ft < 59000.0 else max(0.35, 1.0 - (self.altitude_ft - 59000.0) / 14000.0)

        effective_throttle = self.throttle * engine_factor * high_alt_loss
        if self.water_inj_on and self.water_tank > 0 and engine_factor > 0:
            effective_throttle *= 1.18
            self.water_tank = max(0.0, self.water_tank - dt * 2.2)
            if self.water_tank <= 0:
                self.water_inj_on = False
                self._push_log("ENG", "H2O tank depleted!", ACCENT_AMBER)

        jato_thrust = 0.0
        if self.jato_burn_s > 0:
            self.jato_burn_s = max(0.0, self.jato_burn_s - dt)
            jato_thrust = 1.15

        aero_bonus = (
            self.trees["fuse_aero"] * 0.0085
            + self.trees["nose_aero"] * 0.0095
            + self.trees["wing_aero"] * 0.0070
            + self.trees["vstab_aero"] * 0.0055
            + self.trees["cockpit_aero"] * 0.0065
        )
        drag_mult = max(0.46, 1.18 - aero_bonus)
        if self.vg_sweep_on:
            drag_mult *= 0.78
        if self.shutters_open:
            drag_mult *= 1.02
        if self.parts["nose"].detached:
            drag_mult *= 1.65
        if self.parts["vert_stab"].detached:
            drag_mult *= 1.24
        if not nac_l or not nac_r:
            drag_mult *= 1.12

        alt_speed_bonus = 1.0 + clamp((self.altitude_ft - 30000.0) / 40000.0, -0.25, 0.25)
        target_mach = (effective_throttle * 1.92 * alt_speed_bonus / drag_mult) + jato_thrust
        if engine_factor == 0:
            target_mach = 0.45

        accel_rate = 0.26 if jato_thrust > 0 else 0.15
        self.mach = clamp(self.mach + (target_mach - self.mach) * min(1.0, dt * accel_rate * 2.2), 0.28, 2.45)

        km_per_sec = self.mach * 0.295
        umbra_km_per_sec = self.umbra_mach * 0.295
        self.distance_km += km_per_sec * dt
        self.shadow_offset_km = clamp(self.shadow_offset_km + (km_per_sec - umbra_km_per_sec) * dt, -95.0, 95.0)

        elev_ctrl = (0.5 if not self.parts["elevon_l"].detached else 0.0) + (0.5 if not self.parts["elevon_r"].detached else 0.0)
        if "redundant_hyd" in self.modules:
            elev_ctrl = max(0.45, elev_ctrl + 0.25)

        wing_avg = (self.parts["wing_l"].hp_ratio + self.parts["wing_r"].hp_ratio) * 0.5
        lift_authority = clamp((0.35 + 0.65 * wing_avg) * (0.3 + 0.7 * elev_ctrl) * clamp(self.mach / 0.75, 0.3, 1.2), 0.15, 1.35)
        if self.droop_nose:
            lift_authority *= 1.12

        desired_vs = clamp((self.target_alt_ft - self.altitude_ft) * 0.28, -280.0, 260.0) * lift_authority
        if engine_factor == 0 and not self.landing_ordered:
            desired_vs = min(desired_vs, -190.0)
        if elev_ctrl < 0.5 and not self.autopilot_on:
            desired_vs += math.sin(self.elapsed_s * 2.4) * 95.0

        self.vert_speed_fps = lerp(self.vert_speed_fps, desired_vs, min(1.0, dt * 2.5))
        self.altitude_ft += self.vert_speed_fps * dt
        self.pitch_deg = clamp(self.vert_speed_fps * 0.055 + (1.5 if self.mach < 1.0 else 0.5), -16.0, 18.0)

        if self.altitude_ft <= 0.0 and not self.landing_ordered:
            self.altitude_ft = 0.0
            self._finish_flight("CRASHED", "Terrain impact! Aircraft lost below safe altitude.")
            return

        # Turbulence cells
        self.turb_spawn_cd -= dt
        if self.turb_spawn_cd <= 0:
            self.turb_spawn_cd = random.uniform(7.5, 15.0) if self.mode == GameMode.ARCADE else random.uniform(4.5, 10.5)
            self.turbulence_cells.append(TurbulenceCell(
                x_rel=145.0,
                alt_ft=random.uniform(32000.0, 62000.0),
                height_ft=random.uniform(6000.0, 10500.0),
                width_km=random.uniform(14.0, 26.0),
                intensity=random.uniform(0.45, 1.0),
            ))

        self.in_turbulence = 0.0
        kept_cells: List[TurbulenceCell] = []
        for c in self.turbulence_cells:
            c.x_rel -= km_per_sec * 3.8 * dt
            if abs(c.x_rel) < c.width_km * 0.5 and abs(self.altitude_ft - c.alt_ft) < c.height_ft * 0.5:
                self.in_turbulence = max(self.in_turbulence, c.intensity)
            if c.x_rel > -45.0:
                kept_cells.append(c)
        self.turbulence_cells = kept_cells

        if self.in_turbulence > 0.1 and not self.autopilot_on:
            self.altitude_ft += math.sin(self.elapsed_s * 14.0) * 85.0 * self.in_turbulence * dt

        if self.cryo_on:
            if self.cryo_tank > 0:
                self.cryo_tank = max(0.0, self.cryo_tank - dt * 2.8)
            else:
                self.cryo_on = False
                self._push_log("ENG", "Cryo LN2 reserve empty!", ACCENT_AMBER)

        self._update_wear_and_heat(dt, rho, zone)
        if self.ended:
            return
        self._update_science_collection(dt, zone)
        self._update_effects(raw_dt)

    def _update_wear_and_heat(self, dt: float, rho: float, zone: str) -> None:
        mode_scale = 0.62 if self.mode == GameMode.ARCADE else 1.0
        solar_factor = 0.0 if zone == "TOTALITY" else (0.38 if zone == "PENUMBRA" else 1.0)
        mach_heat = max(0.0, (self.mach ** 2.35) * (0.45 + 1.45 * rho))
        ambient_c = -56.0 + max(0.0, (36000.0 - self.altitude_ft) / 36000.0) * 65.0

        nose_aero_mit = 1.0 - (self.trees["nose_aero"] / 35.0) * 0.42
        wing_aero_mit = 1.0 - (self.trees["wing_aero"] / 55.0) * 0.36
        fuse_mit = 1.0 - (self.trees["fuse_dur"] / 50.0) * 0.35
        vstab_mit = 1.0 - (self.trees["vstab_aero"] / 30.0) * 0.32
        cock_mit = 1.0 - (self.trees["cockpit_prot"] / 30.0) * 0.48
        vg_mit = 0.74 if self.vg_sweep_on else 1.0
        auto_turb_mit = 0.56 if self.autopilot_on else 1.0
        hyd_mit = 0.65 if "redundant_hyd" in self.modules else 1.0

        turb = self.in_turbulence * auto_turb_mit * (1.55 if self.parts["vert_stab"].detached else 1.0)
        if self.parts["elevon_l"].detached and self.parts["elevon_r"].detached:
            turb *= 1.35

        self.shake_intensity = clamp(turb * 0.8 + (0.45 if self.jato_burn_s > 0 else 0.0) + max(0.0, self.mach - 1.95) * 0.4, 0.0, 1.5)

        cryo_drop = 52.0 if self.cryo_on else 0.0
        water_cool = 44.0 if self.water_inj_on else 0.0
        ab_heat = max(0.0, self.throttle - 0.95) * 145.0
        exposed_nose_pen = 50.0 if self.parts["nose"].detached else 0.0

        target_temps = {
            "nose": ambient_c + mach_heat * 36.0 * nose_aero_mit + solar_factor * 42.0 - cryo_drop * 1.15,
            "cockpit": ambient_c + mach_heat * 26.5 * cock_mit + solar_factor * 46.0 * cock_mit + exposed_nose_pen - cryo_drop * 0.9,
            "fuselage": ambient_c + mach_heat * 27.5 * fuse_mit + solar_factor * 38.0 - cryo_drop * 0.95,
            "wing_l": ambient_c + mach_heat * 30.0 * wing_aero_mit * vg_mit + solar_factor * 34.0 - cryo_drop * 0.95,
            "wing_r": ambient_c + mach_heat * 30.0 * wing_aero_mit * vg_mit + solar_factor * 34.0 - cryo_drop * 0.95,
            "elevon_l": ambient_c + mach_heat * 31.5 * wing_aero_mit * vg_mit + solar_factor * 30.0 - cryo_drop * 0.85,
            "elevon_r": ambient_c + mach_heat * 31.5 * wing_aero_mit * vg_mit + solar_factor * 30.0 - cryo_drop * 0.85,
            "vert_stab": ambient_c + mach_heat * 29.0 * vstab_mit + solar_factor * 32.0 - cryo_drop * 0.85,
            "nacelle_l": ambient_c + mach_heat * 24.0 + ab_heat + solar_factor * 24.0 - cryo_drop * 0.7 - water_cool,
            "nacelle_r": ambient_c + mach_heat * 24.0 + ab_heat + solar_factor * 24.0 - cryo_drop * 0.7 - water_cool,
        }

        any_critical_heat = False
        for key, part in self.parts.items():
            if part.detached:
                continue

            part.temp = lerp(part.temp, target_temps[key], min(1.0, dt * 0.55))
            friction_wear = (max(0.0, self.mach - 0.8) ** 1.65) * (0.16 + 0.58 * rho) * mode_scale
            solar_wear = solar_factor * (0.52 if key in ("nose", "cockpit", "wing_l", "wing_r") else 0.34) * mode_scale
            turb_wear = turb * (1.55 if key in ("wing_l", "wing_r", "elevon_l", "elevon_r", "vert_stab") else 0.62) * mode_scale

            if key in ("wing_l", "wing_r"):
                friction_wear *= vg_mit * wing_aero_mit
            elif key in ("elevon_l", "elevon_r"):
                turb_wear *= hyd_mit
            elif key == "nose":
                friction_wear *= nose_aero_mit
            elif key == "cockpit":
                solar_wear *= cock_mit
                if self.parts["nose"].detached:
                    friction_wear *= 2.2
            elif key in ("nacelle_l", "nacelle_r"):
                if self.throttle > 1.05:
                    friction_wear += (self.throttle - 1.0) * 1.15 * mode_scale
                if self.water_inj_on:
                    friction_wear *= 0.65

            total_wear = friction_wear + solar_wear + turb_wear

            if self.realism_mode and part.temp >= part.crit_temp:
                over_c = part.temp - part.crit_temp
                part.overheated_purple = True
                any_critical_heat = True
                total_wear += 1.2 + over_c * 0.14
                part.detach_grace += dt
            else:
                part.overheated_purple = False
                part.detach_grace = max(0.0, part.detach_grace - dt * 0.5)

            part.hp = max(0.0, part.hp - total_wear * dt)

            thermal_snap = (
                self.realism_mode
                and part.detachable
                and part.overheated_purple
                and part.detach_grace > 4.2
                and (part.temp - part.crit_temp) > 16.0
            )
            if part.detachable and (part.hp <= 0.0 or thermal_snap):
                self._detach_part(part, thermal_snap)
            elif not part.detachable and part.hp <= 0.0:
                self._finish_flight("CRASHED", f"Catastrophic {part.label} structural failure!")
                return

        if any_critical_heat and self.alarm_cd <= 0.0:
            self.alarm_cd = 2.6
            self.sound.play_sfx("alarm")
            self.set_alert("CRITICAL OVERHEAT! REDUCE THROTTLE OR COOL!", 2.2)

    def _detach_part(self, part: PartState, by_heat: bool) -> None:
        part.detached = True
        part.hp = 0.0
        self.sound.play_sfx("detach")
        self._push_log("WARN", f"{part.label.upper()} DETACHED ({'HEAT' if by_heat else 'WEAR'})!", ACCENT_RED)
        self.set_alert(f"ALERT: {part.label.upper()} DETACHED!", 3.0)

        px, py = self.aircraft_screen_pos(14, 52, 872, 464)
        offsets = {"nose": (72, 2), "vert_stab": (-66, -24), "elevon_l": (-38, 12), "elevon_r": (-34, 16), "nacelle_l": (-18, 15), "nacelle_r": (-14, 17)}
        ox, oy = offsets.get(part.key, (0, 0))
        self.detached_parts.append(DetachedPart(
            part.label, px + ox, py + oy, -165.0 - random.uniform(20, 75),
            random.uniform(-25, 30), 0.0, random.uniform(-4.5, 4.5),
            SCHEM_PURPLE if by_heat else SCHEM_RED,
        ))
        for _ in range(24):
            self.particles.append(Particle(
                px + ox, py + oy, random.uniform(-220, -40), random.uniform(-70, 70),
                random.uniform(0.4, 1.0), 1.0, random.uniform(3, 8),
                random.choice([ACCENT_RED, ACCENT_AMBER, (255, 240, 160)]), "flame"
            ))

    def _update_science_collection(self, dt: float, zone: str) -> None:
        du_lv = self.trees["data_unit"]
        base_gb_min = (1.65 + du_lv * 0.24) * (1.45 if "corona_filter" in self.modules else 1.0)
        zone_mult = 1.35 if zone == "TOTALITY" else (0.42 if zone == "PENUMBRA" else 0.0)

        if zone == "SUNLIGHT" and self.shutters_open:
            self.data_unit_health = max(10.0, self.data_unit_health - dt * 2.2 * (1.0 - (du_lv / 65.0) * 0.55))
            if self.alarm_cd <= 0.0:
                self.alarm_cd = 4.0
                self._push_log("OBS", "SUNLIGHT ON OPEN OPTICS! CLOSE OPTICS!", ACCENT_RED)
        elif zone == "TOTALITY" and self.shutters_open:
            self.data_unit_health = min(100.0, self.data_unit_health + dt * 0.35)

        gb_rate_min = (base_gb_min * zone_mult * (self.data_unit_health / 100.0)) if self.shutters_open else 0.0
        self.current_gb_per_min = gb_rate_min
        gained = (gb_rate_min / 60.0) * dt

        if "downlink" in self.modules and gained > 0:
            net_frac = 0.32 + (self.trees["internet"] / 50.0) * 0.38
            streamed = gained * net_frac
            self.downlinked_gb += streamed
            self.onboard_gb += (gained - streamed)
        else:
            self.onboard_gb += gained

    def _update_effects(self, raw_dt: float) -> None:
        px, py = self.aircraft_screen_pos(14, 52, 872, 464)
        emit_points = {
            "nose": (72, 2), "cockpit": (38, -4), "fuselage": (-5, 0),
            "wing_l": (-22, 6), "wing_r": (-18, 9), "elevon_l": (-46, 8), "elevon_r": (-44, 10),
            "vert_stab": (-66, -22), "nacelle_l": (-24, 11), "nacelle_r": (-20, 13),
        }
        if len(self.particles) < 200:
            for key, part in self.parts.items():
                ox, oy = emit_points[key]
                hot = self.realism_mode and part.overheated_purple
                if part.detached and key in ("nose", "vert_stab", "nacelle_l", "nacelle_r"):
                    if random.random() < 0.32:
                        self.particles.append(Particle(px + ox, py + oy, -220, random.uniform(-16, 16), 0.5, 0.5, 5, (55, 58, 66), "smoke"))
                elif hot or part.hp_ratio < 0.65:
                    if random.random() < (0.52 if (hot or part.hp_ratio < 0.3) else 0.20):
                        is_fire = hot or part.hp_ratio < 0.25
                        col = random.choice([(255, 110, 30), (255, 220, 80), (195, 70, 255) if hot else (240, 60, 40)]) if is_fire else (42, 44, 50)
                        self.particles.append(Particle(px + ox, py + oy, -200 - self.mach * 75, random.uniform(-20, 15), 0.6, 0.6, 5, col, "flame" if is_fire else "smoke"))
            if self.cryo_on and random.random() < 0.55:
                self.particles.append(Particle(px + random.uniform(-15, 50), py + random.uniform(-5, 8), -240, random.uniform(-12, 12), 0.42, 0.42, 4, (165, 240, 255), "cryo"))
            if self.water_inj_on and random.random() < 0.55:
                self.particles.append(Particle(px - 42, py + 12, -270, random.uniform(-8, 10), 0.38, 0.38, 4.5, (210, 235, 255), "vapor"))

        alive_p: List[Particle] = []
        for p in self.particles:
            p.life -= raw_dt
            if p.life > 0:
                p.x += p.vx * raw_dt
                p.y += p.vy * raw_dt
                if p.kind == "smoke":
                    p.size += 7.5 * raw_dt
                alive_p.append(p)
        self.particles = alive_p

        alive_d: List[DetachedPart] = []
        for d in self.detached_parts:
            d.life -= raw_dt
            if d.life > 0 and d.y < 520:
                d.vy += 175.0 * raw_dt
                d.x += d.vx * raw_dt
                d.y += d.vy * raw_dt
                d.angle += d.ang_vel * raw_dt
                alive_d.append(d)
        self.detached_parts = alive_d

    def _finish_flight(self, outcome: str, reason: str) -> None:
        if self.ended:
            return
        self.ended = True
        total_raw = self.onboard_gb + self.downlinked_gb
        black_box_saved = 0.0

        if outcome in ("LANDED", "COMPLETED"):
            retained, lost = total_raw, 0.0
        else:
            base_ret = self.onboard_gb * 0.50
            lost = self.onboard_gb * 0.50
            if "black_box" in self.modules:
                self.black_box_ejected = True
                black_box_saved = lost * 0.50
                base_ret += black_box_saved
                lost -= black_box_saved
            retained = self.downlinked_gb + base_ret

        bonus_cash = 0
        if outcome == "COMPLETED":
            bonus_cash = {GameMode.ARCADE: 50000, GameMode.REALISM: 150000, GameMode.IRL: 250000}[self.mode]
            if self.mode.value not in self.save.completed_modes:
                self.save.completed_modes.append(self.mode.value)

        self.save.unsold_gb += retained
        self.save.cash += bonus_cash
        prev_best = self.save.best_time.get(self.mode.value, 0.0)
        new_rec = self.elapsed_s > prev_best
        if new_rec:
            self.save.best_time[self.mode.value] = self.elapsed_s
        self.save.save()

        self.debrief = FlightDebrief(
            self.mode, outcome, reason, self.elapsed_s, total_raw,
            self.downlinked_gb, retained, lost, black_box_saved, bonus_cash, new_rec
        )


# ==============================================================================
# VECTOR RENDERING HELPERS
# ==============================================================================
class UIAssets:
    def __init__(self) -> None:
        font_names = "consolas,dejavusansmono,lucidaconsole,monospace"
        self.f_xs = pygame.font.SysFont(font_names, 11)
        self.f_sm = pygame.font.SysFont(font_names, 13)
        self.f_md = pygame.font.SysFont(font_names, 16, bold=True)
        self.f_lg = pygame.font.SysFont(font_names, 22, bold=True)
        self.f_xl = pygame.font.SysFont(font_names, 34, bold=True)
        self.glow_surf = pygame.Surface((150, 90), pygame.SRCALPHA)
        self.umbra_surf = pygame.Surface((260, 464), pygame.SRCALPHA)


def draw_panel(surf: pygame.Surface, rect: pygame.Rect, border_col=PANEL_BORDER, bg_col=PANEL_BG, radius: int = 6) -> None:
    pygame.draw.rect(surf, bg_col, rect, border_radius=radius)
    pygame.draw.rect(surf, border_col, rect, width=1, border_radius=radius)


def draw_text(surf: pygame.Surface, font: pygame.font.Font, text: str, x: int, y: int,
              color=TEXT_WHITE, align: str = "topleft") -> pygame.Rect:
    img = font.render(text, True, color)
    r = img.get_rect(**{align: (x, y)})
    surf.blit(img, r)
    return r


def draw_button(surf: pygame.Surface, font: pygame.font.Font, rect: pygame.Rect, label: str,
                mouse_pos: Tuple[int, int], enabled: bool = True, active: bool = False,
                accent=ACCENT_CYAN, sub_label: str = "") -> None:
    hovered = enabled and rect.collidepoint(mouse_pos)
    if not enabled:
        bg, bd, tc = (18, 22, 28), (38, 46, 58), (82, 94, 110)
    elif active:
        bg, bd, tc = lerp_color(PANEL_BG_ALT, accent, 0.25), accent, TEXT_WHITE
    elif hovered:
        bg, bd, tc = lerp_color(PANEL_BG_ALT, accent, 0.16), accent, TEXT_WHITE
    else:
        bg, bd, tc = PANEL_BG_ALT, lerp_color(PANEL_BORDER, accent, 0.35), TEXT_WHITE

    pygame.draw.rect(surf, bg, rect, border_radius=5)
    pygame.draw.rect(surf, bd, rect, width=2 if active or hovered else 1, border_radius=5)
    if sub_label:
        draw_text(surf, font, label, rect.centerx, rect.centery - 7, tc, "center")
        draw_text(surf, font, sub_label, rect.centerx, rect.centery + 9, lerp_color(tc, accent, 0.5) if enabled else tc, "center")
    else:
        draw_text(surf, font, label, rect.centerx, rect.centery, tc, "center")


# ==============================================================================
# SIDE-VIEW CONCORDE & SIMPLE HUD VIEWPORT
# ==============================================================================
def render_side_viewport(surf: pygame.Surface, sim: ConcordeSim, ui: UIAssets, sound: SoundEngine, rect: pygame.Rect) -> None:
    vx, vy, vw, vh = rect.x, rect.y, rect.w, rect.h
    surf.set_clip(rect)

    alt_t = clamp(sim.altitude_ft / 65000.0, 0.0, 1.0)
    darkness = clamp(1.0 - (abs(sim.shadow_offset_km) - 10.0) / 30.0, 0.0, 1.0)

    sky_top = lerp_color(lerp_color((28, 72, 145), (5, 10, 26), alt_t), (4, 5, 12), darkness * 0.90)
    sky_bot = lerp_color(lerp_color((92, 152, 215), (22, 48, 95), alt_t), lerp_color((24, 14, 42), (10, 8, 22), alt_t), darkness * 0.88)

    bands = 12
    bh = vh // bands + 1
    for i in range(bands):
        pygame.draw.rect(surf, lerp_color(sky_top, sky_bot, i / (bands - 1)), (vx, vy + i * bh, vw, bh + 1))

    star_vis = clamp(max(alt_t * 0.85, darkness * 0.95) - 0.15, 0.0, 1.0)
    if star_vis > 0.05:
        sc = int(215 * star_vis)
        for sx, sy, srad in sim.stars:
            if sy < 0.78:
                pygame.draw.circle(surf, (sc, sc, min(255, sc + 20)), (int(vx + sx * vw), int(vy + sy * vh)), srad)

    sun_x, sun_y = int(vx + vw * 0.78 - sim.shadow_offset_km * 1.1), int(vy + 76)
    if darkness > 0.55:
        pulse = 1.0 + 0.06 * sound.beat_pulse
        pygame.draw.circle(surf, (70, 40, 110), (sun_x, sun_y), int(44 * pulse))
        pygame.draw.circle(surf, (175, 130, 240), (sun_x, sun_y), int(28 * pulse), 2)
        pygame.draw.circle(surf, (235, 225, 255), (sun_x, sun_y), 20, 2)
        pygame.draw.circle(surf, (6, 6, 12), (sun_x, sun_y), 18)
    else:
        pygame.draw.circle(surf, (255, 210, 90), (sun_x, sun_y), 30)
        pygame.draw.circle(surf, (255, 250, 215), (sun_x, sun_y), 18)
        if darkness > 0.05:
            pygame.draw.circle(surf, sky_top, (sun_x - int((1.0 - darkness) * 34), sun_y), 17)

    # Umbra Column
    umbra_center_x = vx + vw * 0.42 - sim.shadow_offset_km * 3.8
    ui.umbra_surf.fill((0, 0, 0, 0))
    pygame.draw.polygon(ui.umbra_surf, (8, 4, 22, 115), [(70, 0), (190, 0), (245, 464), (15, 464)])
    pygame.draw.line(ui.umbra_surf, (150, 80, 240, 95), (70, 0), (15, 464), 2)
    pygame.draw.line(ui.umbra_surf, (150, 80, 240, 95), (190, 0), (245, 464), 2)
    surf.blit(ui.umbra_surf, (int(umbra_center_x - 130), vy))

    # Saharan Africa Terrain
    ground_y = vy + vh - 28
    scroll = sim.distance_km * 18.0
    terrain_pts = [(vx, vy + vh)]
    for i in range(29):
        gx = vx + (i / 28) * vw
        h = math.sin((gx + scroll) * 0.012) * 8.0 + math.cos((gx + scroll) * 0.031) * 4.5
        terrain_pts.append((int(gx), int(ground_y + h)))
    terrain_pts.append((vx + vw, vy + vh))
    pygame.draw.polygon(surf, lerp_color((148, 108, 62), (24, 18, 36), darkness * 0.85), terrain_pts)

    # Turbulence Cells
    px_ac, py_ac = sim.aircraft_screen_pos(vx, vy, vw, vh)
    has_radar = "vortex_radar" in sim.modules
    for cell in sim.turbulence_cells:
        cx = px_ac + cell.x_rel * 5.2
        cy = vy + vh * (0.86 - clamp(cell.alt_ft / 66000.0, 0.0, 1.0) * 0.64)
        crect = pygame.Rect(int(cx - cell.width_km * 2.6), int(cy - max(18.0, (cell.height_ft / 66000.0) * vh * 0.32)),
                            int(cell.width_km * 5.2), int(max(18.0, (cell.height_ft / 66000.0) * vh * 0.64)))
        if has_radar:
            pygame.draw.rect(surf, ACCENT_RED if cell.intensity > 0.72 else ACCENT_AMBER, crect, 1, border_radius=6)
            draw_text(surf, ui.f_xs, f"TURB {int(cell.intensity * 100)}%", crect.centerx, crect.top + 8, ACCENT_AMBER, "center")
        elif abs(cell.x_rel) < 55:
            for k in range(3):
                ly = crect.top + (k + 1) * (crect.h / 4)
                pygame.draw.line(surf, (150, 170, 210), (crect.left + 6, int(ly)), (crect.right - 6, int(ly)), 1)

    for p in sim.particles:
        alpha_t = clamp(p.life / p.max_life, 0.0, 1.0)
        col = lerp_color((25, 25, 30), p.color, alpha_t) if p.kind == "smoke" else p.color
        pygame.draw.circle(surf, col, (int(p.x), int(p.y)), max(1, int(p.size)))

    for d in sim.detached_parts:
        ca, sa = math.cos(d.angle), math.sin(d.angle)
        pts = [(int(d.x + x * ca - y * sa), int(d.y + x * sa + y * ca)) for x, y in [(-14, -4), (14, -3), (10, 5), (-12, 4)]]
        pygame.draw.polygon(surf, d.color, pts)
        pygame.draw.polygon(surf, ACCENT_AMBER, pts, 1)

    sx_off = random.uniform(-2.5, 2.5) * sim.shake_intensity
    sy_off = random.uniform(-2.5, 2.5) * sim.shake_intensity
    _draw_concorde_side(surf, sim, ui, sound, px_ac + sx_off, py_ac + sy_off)

    # Clean, Uncluttered Viewport Corner Telemetry
    mach_col = ACCENT_PURPLE if sim.mach >= 2.0 else (ACCENT_AMBER if sim.mach >= 1.0 else ACCENT_CYAN)
    draw_text(surf, ui.f_lg, f"Mach {sim.mach:.2f}", vx + 14, vy + 12, mach_col)
    draw_text(surf, ui.f_xs, f"Umbra Speed: M {sim.umbra_mach:.2f}", vx + 14, vy + 38, ACCENT_PURPLE)

    draw_text(surf, ui.f_lg, f"{int(sim.altitude_ft):,} FT", vx + vw - 14, vy + 12, TEXT_WHITE, "topright")
    draw_text(surf, ui.f_xs, f"Target: {int(sim.target_alt_ft):,} FT", vx + vw - 14, vy + 38, ACCENT_CYAN, "topright")

    # Simple Top-Center Status Pill
    zone = sim.shadow_zone()
    if zone == "TOTALITY":
        zcol, ztxt = ACCENT_PURPLE, f"IN TOTALITY  (+{sim.current_gb_per_min:.1f} GB/min)"
    elif zone == "PENUMBRA":
        zcol, ztxt = ACCENT_AMBER, f"PENUMBRA ({'BEHIND' if sim.shadow_offset_km < 0 else 'AHEAD'} {abs(sim.shadow_offset_km):.0f} km)"
    else:
        zcol, ztxt = ACCENT_RED, f"IN SUNLIGHT! ({'SPEED UP' if sim.shadow_offset_km < 0 else 'SLOW DOWN'} -> UMBRA)"

    pill = pygame.Rect(vx + vw // 2 - 165, vy + 10, 330, 26)
    pygame.draw.rect(surf, (12, 16, 24), pill, border_radius=13)
    pygame.draw.rect(surf, zcol, pill, 1, border_radius=13)
    draw_text(surf, ui.f_sm, ztxt, pill.centerx, pill.centery, zcol, "center")

    if sim.alert_timer > 0 and sim.alert_banner:
        ar = pygame.Rect(vx + vw // 2 - 220, vy + 44, 440, 26)
        pygame.draw.rect(surf, (65, 10, 18), ar, border_radius=4)
        pygame.draw.rect(surf, ACCENT_RED, ar, 2, border_radius=4)
        draw_text(surf, ui.f_sm, sim.alert_banner, ar.centerx, ar.centery, TEXT_WHITE, "center")

    # Subtle Hardtekk Spectrum Equalizer
    for i, val in enumerate(sound.spectrum):
        bh_eq = int(val * 24)
        pygame.draw.rect(surf, lerp_color(ACCENT_CYAN, ACCENT_PURPLE, i / 13.0), (vx + 14 + i * 7, vy + vh - 8 - bh_eq, 5, bh_eq))

    surf.set_clip(None)
    pygame.draw.rect(surf, PANEL_BORDER, rect, 1)


def _draw_concorde_side(surf: pygame.Surface, sim: ConcordeSim, ui: UIAssets, sound: SoundEngine, ax: float, ay: float) -> None:
    ang = -math.radians(sim.pitch_deg)
    ca, sa = math.cos(ang), math.sin(ang)

    def rot(lx: float, ly: float) -> Tuple[int, int]:
        return (int(ax + lx * ca - ly * sa), int(ay + lx * sa + ly * ca))

    if sim.mach >= 2.0 and not sim.parts["nose"].detached:
        glow_t = clamp((sim.mach - 2.0) / 0.30, 0.0, 1.0)
        glow_col = lerp_color((255, 55, 35), (195, 45, 255), glow_t)
        ui.glow_surf.fill((0, 0, 0, 0))
        pygame.draw.ellipse(ui.glow_surf, (*glow_col, 70), (20, 16, 110, 58))
        pygame.draw.ellipse(ui.glow_surf, (*glow_col, 130), (45, 26, 70, 38))
        nose_p = rot(68, 2)
        surf.blit(ui.glow_surf, (nose_p[0] - 85, nose_p[1] - 45))

    if sim.mach >= 1.0:
        cone_angle = math.asin(clamp(1.0 / sim.mach, 0.35, 0.99))
        tip = rot(80 if not sim.parts["nose"].detached else 52, 2)
        dx, dy = -math.cos(cone_angle) * 135, math.sin(cone_angle) * 135
        pygame.draw.line(surf, (150, 225, 255), tip, (int(tip[0] + dx), int(tip[1] - dy)), 1)
        pygame.draw.line(surf, (150, 225, 255), tip, (int(tip[0] + dx), int(tip[1] + dy)), 1)

    nac_count = (1 if not sim.parts["nacelle_l"].detached else 0) + (1 if not sim.parts["nacelle_r"].detached else 0)
    if nac_count > 0 and sim.throttle > 0.35:
        flame_len = 14 + sim.throttle * 26 + sound.beat_pulse * 12
        ab_mode = sim.throttle > 1.05
        fcol = (95, 190, 255) if sim.water_inj_on else ((255, 145, 45) if ab_mode else (180, 210, 255))
        for idx in range(nac_count):
            ny = 10 + idx * 3
            pygame.draw.polygon(surf, fcol, [rot(-44, ny - 3), rot(-44, ny + 3), rot(-44 - flame_len, ny)])
            if ab_mode:
                pygame.draw.polygon(surf, (255, 245, 190), [rot(-44, ny - 1.5), rot(-44, ny + 1.5), rot(-44 - flame_len * 0.55, ny)])

    if sim.jato_burn_s > 0:
        jlen = 65 + random.uniform(0, 18)
        pygame.draw.polygon(surf, ACCENT_AMBER, [rot(-38, 6), rot(-38, 12), rot(-38 - jlen, 9)])

    if not sim.parts["vert_stab"].detached:
        pts = [rot(-38, -3), rot(-68, -26), rot(-74, -26), rot(-64, -3)]
        pygame.draw.polygon(surf, sim.parts["vert_stab"].schematic_color(sim.realism_mode), pts)
        pygame.draw.polygon(surf, (70, 85, 110), pts, 1)

    fuse_pts = [rot(-66, -3), rot(38, -5), rot(50, -1), rot(50, 5), rot(-64, 6)]
    pygame.draw.polygon(surf, sim.parts["fuselage"].schematic_color(sim.realism_mode), fuse_pts)
    pygame.draw.polygon(surf, (80, 95, 120), fuse_pts, 1)

    pygame.draw.line(surf, ACCENT_CYAN if sim.shutters_open else (50, 60, 75), rot(-10, -5), rot(12, -5), 3)

    cock_pts = [rot(34, -5), rot(48, -5), rot(55, -1), rot(34, -1)]
    pygame.draw.polygon(surf, sim.parts["cockpit"].schematic_color(sim.realism_mode), cock_pts)
    pygame.draw.line(surf, (35, 175, 235), rot(41, -4), rot(51, -2), 2)

    if not sim.parts["nose"].detached:
        ncol = sim.parts["nose"].schematic_color(sim.realism_mode)
        if sim.mach >= 2.0:
            ncol = lerp_color(ncol, lerp_color((255, 70, 45), (205, 60, 255), clamp((sim.mach - 2.0) / 0.30, 0.0, 1.0)), 0.78)
        pts = [rot(50, -1), rot(80, 9.0 if sim.droop_nose else 1.5), rot(50, 5)]
        pygame.draw.polygon(surf, ncol, pts)
        pygame.draw.polygon(surf, (90, 100, 125), pts, 1)
    else:
        pygame.draw.line(surf, ACCENT_RED, rot(50, -2), rot(50, 6), 3)

    sweep_dx = -8 if sim.vg_sweep_on else 0
    wpts = [rot(24, 3), rot(-48 + sweep_dx, 8), rot(-52 + sweep_dx, 4), rot(8, 2)]
    pygame.draw.polygon(surf, sim.parts["wing_l"].schematic_color(sim.realism_mode), wpts)
    pygame.draw.polygon(surf, (70, 85, 110), wpts, 1)

    if not sim.parts["elevon_l"].detached:
        pygame.draw.polygon(surf, sim.parts["elevon_l"].schematic_color(sim.realism_mode),
                            [rot(-48 + sweep_dx, 7), rot(-60 + sweep_dx, 8), rot(-60 + sweep_dx, 5), rot(-48 + sweep_dx, 5)])

    for idx, nkey in enumerate(("nacelle_l", "nacelle_r")):
        if not sim.parts[nkey].detached:
            ny = 7 + idx * 3
            pygame.draw.polygon(surf, sim.parts[nkey].schematic_color(sim.realism_mode),
                                [rot(-8, ny), rot(-44, ny), rot(-44, ny + 4), rot(-10, ny + 4)])


# ==============================================================================
# RIGHT SIDEBAR: CLEAN 7-COLOR SCHEMATIC + RADIO LOG
# ==============================================================================
def render_right_sidebar(surf: pygame.Surface, sim: ConcordeSim, ui: UIAssets, rect: pygame.Rect) -> None:
    draw_panel(surf, rect)
    draw_text(surf, ui.f_md, "AIRCRAFT STATUS (7-COLOR)", rect.x + 12, rect.y + 8, ACCENT_CYAN)

    # Big Clean Top-Down Concorde Schematic
    cx, cy = rect.centerx, rect.y + 160
    rm = sim.realism_mode

    def draw_part(key: str, pts: List[Tuple[int, int]]) -> None:
        p = sim.parts[key]
        pygame.draw.polygon(surf, p.schematic_color(rm), pts)
        if p.detached:
            pygame.draw.polygon(surf, ACCENT_RED, pts, 1)
        elif rm and p.overheated_purple:
            pygame.draw.polygon(surf, (255, 220, 255), pts, 2)
        else:
            pygame.draw.polygon(surf, (45, 58, 76), pts, 1)

    draw_part("wing_l", [(cx - 9, cy - 42), (cx - 62, cy + 44), (cx - 62, cy + 68), (cx - 9, cy + 68)])
    draw_part("wing_r", [(cx + 9, cy - 42), (cx + 62, cy + 44), (cx + 62, cy + 68), (cx + 9, cy + 68)])
    draw_part("elevon_l", [(cx - 61, cy + 70), (cx - 18, cy + 70), (cx - 18, cy + 80), (cx - 61, cy + 80)])
    draw_part("elevon_r", [(cx + 18, cy + 70), (cx + 61, cy + 70), (cx + 61, cy + 80), (cx + 18, cy + 80)])
    draw_part("nacelle_l", [(cx - 41, cy + 36), (cx - 24, cy + 36), (cx - 24, cy + 75), (cx - 41, cy + 75)])
    draw_part("nacelle_r", [(cx + 24, cy + 36), (cx + 41, cy + 36), (cx + 41, cy + 75), (cx + 24, cy + 75)])
    draw_part("fuselage", [(cx - 9, cy - 64), (cx + 9, cy - 64), (cx + 9, cy + 80), (cx - 9, cy + 80)])
    draw_part("cockpit", [(cx - 8, cy - 88), (cx + 8, cy - 88), (cx + 9, cy - 64), (cx - 9, cy - 64)])
    draw_part("nose", [(cx, cy - 124), (cx + 8, cy - 88), (cx - 8, cy - 88)])
    draw_part("vert_stab", [(cx - 4, cy + 45), (cx + 4, cy + 45), (cx + 4, cy + 90), (cx - 4, cy + 90)])

    # Simple Callouts directly beside key parts
    nose_p = sim.parts["nose"]
    draw_text(surf, ui.f_xs, f"NOSE {int(nose_p.temp)}C", cx + 18, cy - 106, ACCENT_PURPLE if nose_p.overheated_purple else TEXT_DIM)
    avg_hp = sum(p.hp_ratio for p in sim.parts.values()) / len(sim.parts)
    max_temp = max((p.temp for p in sim.parts.values() if not p.detached), default=-40.0)
    draw_text(surf, ui.f_sm, f"INTEGRITY: {int(avg_hp * 100)}%", rect.x + 12, rect.y + 34, ACCENT_GREEN if avg_hp > 0.6 else ACCENT_AMBER)
    draw_text(surf, ui.f_sm, f"MAX TEMP: {int(max_temp)}°C", rect.right - 12, rect.y + 34,
              ACCENT_PURPLE if (rm and max_temp >= nose_p.crit_temp) else TEXT_WHITE, "topright")

    # 7-Color Legend strip
    ly = rect.y + 260
    legend = [
        (SCHEM_WHITE, "OK"), (SCHEM_YELLOW, "MIN"), (SCHEM_ORANGE, "DMG"),
        (SCHEM_RED, "SEV"), (SCHEM_DARK_RED, "CRT"), (SCHEM_BLACK, "DET"),
        (SCHEM_PURPLE, "HEAT" if rm else "---"),
    ]
    for i, (lc, lbl) in enumerate(legend):
        lx = rect.x + 14 + i * 50
        pygame.draw.rect(surf, lc, (lx, ly, 10, 10))
        pygame.draw.rect(surf, (90, 105, 130), (lx, ly, 10, 10), 1)
        draw_text(surf, ui.f_xs, lbl, lx + 13, ly - 1, TEXT_DIM)

    # Radio Comms & Queue (Simple & Clear)
    q_rect = pygame.Rect(rect.x + 10, rect.y + 282, rect.w - 20, 172)
    draw_panel(surf, q_rect, border_col=(36, 50, 70), bg_col=(11, 15, 22))
    lag_lbl = "INSTANT (ARCADE)" if sim.instant_orders else f"RADIO LAG: {sim.radio_latency:.2f}s"
    draw_text(surf, ui.f_xs, lag_lbl, q_rect.x + 10, q_rect.y + 8, ACCENT_GREEN if sim.instant_orders else ACCENT_AMBER)

    if sim.order_queue:
        o = sim.order_queue[0]
        frac = 1.0 - clamp(o.remaining / max(0.01, o.total_delay), 0.0, 1.0)
        bar_bg = pygame.Rect(q_rect.x + 10, q_rect.y + 26, q_rect.w - 20, 14)
        pygame.draw.rect(surf, (24, 34, 48), bar_bg, border_radius=3)
        pygame.draw.rect(surf, ACCENT_CYAN, (bar_bg.x, bar_bg.y, max(0, int(bar_bg.w * frac)), bar_bg.h), border_radius=3)
        draw_text(surf, ui.f_xs, f"TX: {o.label} ({o.remaining:.1f}s)", bar_bg.x + 6, bar_bg.y + 1, TEXT_WHITE)
    else:
        draw_text(surf, ui.f_xs, "CHANNEL READY", q_rect.x + 10, q_rect.y + 26, TEXT_DIM)

    log_y = q_rect.y + 50
    for sender, msg, col in sim.radio_log[-6:]:
        line = f"{sender}: {msg}"
        if len(line) > 47:
            line = line[:44] + "..."
        draw_text(surf, ui.f_xs, line, q_rect.x + 10, log_y, col)
        log_y += 19


# ==============================================================================
# SLIM BOTTOM COMMAND CONSOLE (SLIDERS + ONLY CONTEXTUAL TRIGGERS)
# ==============================================================================
SLIDER_THR_RECT = pygame.Rect(28, 578, 300, 26)
SLIDER_ALT_RECT = pygame.Rect(360, 578, 320, 26)


def get_tactical_buttons(sim: ConcordeSim) -> List[Tuple[str, pygame.Rect, str, str, bool, Tuple[int, int, int]]]:
    """Only shows actionable tactical triggers—never crowds screen with locked clutter."""
    items: List[Tuple[str, str, str, bool, Tuple[int, int, int]]] = []

    if "auto_shutters" not in sim.modules:
        items.append(("shutters", "[2] OPTICS", "OPEN" if sim.shutters_open else "CLOSED", sim.shutters_open, ACCENT_CYAN))
    if "jato" in sim.modules:
        items.append(("jato", "[SPACE] JATO", f"{sim.jato_charges} LEFT" if sim.jato_burn_s <= 0 else "BURNING!", sim.jato_burn_s > 0, ACCENT_AMBER))
    if "cryo_cool" in sim.modules:
        items.append(("cryo", "[C] CRYO", f"{int(sim.cryo_tank)}% LN2", sim.cryo_on, ACCENT_CYAN))
    if "water_inj" in sim.modules:
        items.append(("water_inj", "[H] H2O INJ", f"{int(sim.water_tank)}% H2O", sim.water_inj_on, ACCENT_BLUE))

    res = []
    x0, y0 = 716, 566
    bw = 122 if len(items) <= 4 else 110
    for idx, (bid, title, sub, active, acc) in enumerate(items):
        res.append((bid, pygame.Rect(x0 + idx * (bw + 10), y0, bw, 50), title, sub, active, acc))
    return res


def render_bottom_console(surf: pygame.Surface, sim: ConcordeSim, ui: UIAssets, mouse_pos: Tuple[int, int]) -> None:
    draw_panel(surf, pygame.Rect(14, 524, 1252, 184))

    # 1. Clickable / Draggable Throttle Slider
    draw_text(surf, ui.f_md, f"THROTTLE: {int(sim.throttle * 100)}%" + (" [AFTERBURNER]" if sim.throttle > 1.05 else ""),
              28, 544, ACCENT_AMBER if sim.throttle > 1.05 else ACCENT_CYAN)
    r_thr = SLIDER_THR_RECT
    pygame.draw.rect(surf, (22, 30, 42), r_thr, border_radius=5)
    # 100% cruise boundary mark
    ab_x = r_thr.x + int(r_thr.w * ((1.00 - 0.25) / 1.10))
    pygame.draw.rect(surf, (55, 32, 18), (ab_x, r_thr.y, r_thr.right - ab_x, r_thr.h), border_radius=4)
    fill_t = clamp((sim.throttle - 0.25) / 1.10, 0.0, 1.0)
    fill_col = ACCENT_AMBER if sim.throttle > 1.05 else ACCENT_CYAN
    pygame.draw.rect(surf, fill_col, (r_thr.x, r_thr.y, max(4, int(r_thr.w * fill_t)), r_thr.h), border_radius=5)
    pygame.draw.line(surf, TEXT_WHITE, (ab_x, r_thr.y - 2), (ab_x, r_thr.bottom + 2), 2)
    pygame.draw.rect(surf, PANEL_BORDER, r_thr, 1, border_radius=5)
    draw_text(surf, ui.f_xs, "CLICK/DRAG BAR  OR  [A/D]  |  [X] MAX AB", 28, 612, TEXT_DIM)

    # 2. Clickable / Draggable Target Altitude Slider
    draw_text(surf, ui.f_md, f"TARGET ALTITUDE: {int(sim.target_alt_ft):,} FT", 360, 544, ACCENT_CYAN)
    r_alt = SLIDER_ALT_RECT
    pygame.draw.rect(surf, (22, 30, 42), r_alt, border_radius=5)
    # Sweet-spot 50k..60k corridor highlight
    opt_x1 = r_alt.x + int(r_alt.w * ((50000 - 6000) / 60000.0))
    opt_x2 = r_alt.x + int(r_alt.w * ((60000 - 6000) / 60000.0))
    pygame.draw.rect(surf, (22, 54, 42), (opt_x1, r_alt.y, opt_x2 - opt_x1, r_alt.h))
    fill_a = clamp((sim.target_alt_ft - 6000.0) / 60000.0, 0.0, 1.0)
    kx = r_alt.x + int(r_alt.w * fill_a)
    pygame.draw.rect(surf, ACCENT_CYAN, (r_alt.x, r_alt.y, max(4, kx - r_alt.x), r_alt.h), border_radius=5)
    pygame.draw.rect(surf, TEXT_WHITE, (kx - 3, r_alt.y - 2, 6, r_alt.h + 4), border_radius=2)
    pygame.draw.rect(surf, PANEL_BORDER, r_alt, 1, border_radius=5)
    draw_text(surf, ui.f_xs, "CLICK/DRAG BAR  OR  [W/S]  |  GREEN = OPTIMAL CRUISE", 360, 612, TEXT_DIM)

    # 3. Tactical Triggers & Auto-Module Badges
    draw_text(surf, ui.f_md, "TACTICAL SYSTEMS", 716, 540, ACCENT_PURPLE)
    t_btns = get_tactical_buttons(sim)
    if t_btns:
        for _, rect, lbl, sub, active, acc in t_btns:
            draw_button(surf, ui.f_xs, rect, lbl, mouse_pos, enabled=True, active=active, accent=acc, sub_label=sub)
    else:
        draw_text(surf, ui.f_sm, "All installed systems automated! Buy active gadgets in Hangar.", 716, 578, TEXT_DIM)

    # Sleek Bottom Strip: Shadow Radar Mini-Bar + Active Auto-Modules + Data Summary
    rad = pygame.Rect(28, 646, 560, 44)
    draw_panel(surf, rad, border_col=(42, 48, 68), bg_col=(11, 15, 22))
    bar_r = pygame.Rect(rad.x + 14, rad.y + 10, rad.w - 28, 12)
    pygame.draw.rect(surf, (95, 72, 22), bar_r)
    pen_w, umb_w = int(bar_r.w * 0.36), int(bar_r.w * 0.14)
    pygame.draw.rect(surf, (68, 44, 102), (bar_r.centerx - pen_w // 2, bar_r.y, pen_w, bar_r.h))
    pygame.draw.rect(surf, (18, 12, 34), (bar_r.centerx - umb_w // 2, bar_r.y, umb_w, bar_r.h))
    mx = int(bar_r.centerx + clamp(sim.shadow_offset_km / 95.0, -1.0, 1.0) * (bar_r.w * 0.46))
    pygame.draw.polygon(surf, ACCENT_CYAN, [(mx, bar_r.y - 3), (mx - 5, bar_r.bottom + 3), (mx + 5, bar_r.bottom + 3)])
    draw_text(surf, ui.f_xs, f"SUN (BEHIND)             UMBRA CENTER ({sim.shadow_offset_km:+.1f} KM)             SUN (AHEAD)",
              bar_r.centerx, bar_r.bottom + 4, TEXT_DIM, "midtop")

    # Auto-Installed Chips & Data Counter
    auto_tags = [
        ("AUTO-OPTICS", "auto_shutters" in sim.modules),
        ("DROOP", "droop_nose" in sim.modules),
        ("VG-SWEEP", "vg_wings" in sim.modules),
        ("AUTOPILOT", "autopilot" in sim.modules),
        ("DOWNLINK", "downlink" in sim.modules),
        ("BLACKBOX", "black_box" in sim.modules),
    ]
    tx = 608
    draw_text(surf, ui.f_xs, "ACTIVE AUTO-SYSTEMS:", tx, 646, TEXT_DIM)
    cx_tag = tx
    for tag, has_it in auto_tags:
        tcol = ACCENT_GREEN if has_it else (45, 52, 66)
        pygame.draw.rect(surf, (16, 32, 24) if has_it else (14, 18, 24), (cx_tag, 664, 74, 20), border_radius=4)
        pygame.draw.rect(surf, tcol, (cx_tag, 664, 74, 20), 1, border_radius=4)
        draw_text(surf, ui.f_xs, tag, cx_tag + 37, 674, tcol, "center")
        cx_tag += 79

    draw_text(surf, ui.f_sm, f"DATA: {sim.onboard_gb:.1f} GB ONBOARD  |  {sim.downlinked_gb:.1f} GB SAFE  ({fmt_money((sim.onboard_gb + sim.downlinked_gb) * 1000)})",
              1252, 656, ACCENT_AMBER, "topright")


# ==============================================================================
# MAIN APPLICATION & SCREENS
# ==============================================================================
class GameApp:
    def __init__(self) -> None:
        pygame.init()
        try:
            self.screen = pygame.display.set_mode((SCREEN_W, SCREEN_H), pygame.SCALED | pygame.RESIZABLE)
        except pygame.error:
            self.screen = pygame.display.set_mode((SCREEN_W, SCREEN_H))
        pygame.display.set_caption("Eclipse Chase: CONCORDE")
        self.clock = pygame.time.Clock()
        self.ui = UIAssets()
        self.save = SaveData()
        self.sound = SoundEngine(self.save.audio_enabled)

        self.state = "MENU"
        self.selected_mode = GameMode.ARCADE
        self.sim: Optional[ConcordeSim] = None
        self.menu_bg_time = 0.0
        self.reset_confirm_timer = 0.0
        self.irl_no_pause_timer = 0.0
        self.dragging_slider: Optional[str] = None
        self.running = True

    def run(self) -> None:
        while self.running:
            raw_dt = min(self.clock.tick(FPS) / 1000.0, 0.05)
            fps_now = self.clock.get_fps()
            mouse_pos = pygame.mouse.get_pos()

            if self.reset_confirm_timer > 0:
                self.reset_confirm_timer = max(0.0, self.reset_confirm_timer - raw_dt)
            if self.irl_no_pause_timer > 0:
                self.irl_no_pause_timer = max(0.0, self.irl_no_pause_timer - raw_dt)

            if self.state == "FLIGHT" and self.sim and not self.sim.paused and not self.sim.ended:
                self.sound.update(raw_dt, clamp((self.sim.mach - 0.8) / 1.4, 0.25, 1.0), active_flight=True)
            else:
                self.sound.update(raw_dt, 0.35, active_flight=False)

            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    self.running = False
                    break
                elif ev.type == pygame.KEYDOWN:
                    self._handle_key(ev.key)
                elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                    self._handle_click(ev.pos)
                elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1:
                    self.dragging_slider = None
                elif ev.type == pygame.MOUSEMOTION and self.dragging_slider and self.state == "FLIGHT" and self.sim:
                    self._apply_slider_drag(ev.pos, is_release=False)

            if self.state == "MENU":
                self.menu_bg_time += raw_dt
                self._draw_menu(mouse_pos)
            elif self.state == "HANGAR":
                self._draw_hangar(mouse_pos)
            elif self.state == "GDD":
                self._draw_gdd_help(mouse_pos)
            elif self.state == "FLIGHT" and self.sim:
                self.sim.update(raw_dt)
                self._draw_flight(mouse_pos, fps_now)

            pygame.display.flip()

        self.save.audio_enabled = self.sound.enabled
        self.save.save()
        pygame.quit()

    def _start_flight(self, mode: GameMode) -> None:
        self.selected_mode = mode
        self.sim = ConcordeSim(mode, self.save, self.sound)
        self.dragging_slider = None
        self.state = "FLIGHT"

    def _apply_slider_drag(self, pos: Tuple[int, int], is_release: bool = True) -> None:
        if not self.sim or self.sim.paused or self.sim.ended:
            return
        if self.dragging_slider == "thr":
            t = clamp((pos[0] - SLIDER_THR_RECT.x) / SLIDER_THR_RECT.w, 0.0, 1.0)
            val = round(0.25 + t * 1.10, 2)
            self.sim.issue_order("throttle_set", f"THROTTLE {int(val * 100)}%", val)
        elif self.dragging_slider == "alt":
            t = clamp((pos[0] - SLIDER_ALT_RECT.x) / SLIDER_ALT_RECT.w, 0.0, 1.0)
            val = round((6000.0 + t * 60000.0) / 1000.0) * 1000.0
            self.sim.issue_order("alt_set", f"ALT {int(val):,} FT", val)

    def _handle_key(self, key: int) -> None:
        if key == pygame.K_m:
            self.save.audio_enabled = self.sound.toggle()
            self.save.save()
            return

        if self.state == "MENU":
            if key == pygame.K_RETURN:
                self._start_flight(self.selected_mode)
            elif key == pygame.K_h:
                self.state = "HANGAR"
            return

        if self.state in ("HANGAR", "GDD"):
            if key == pygame.K_ESCAPE:
                self.state = "MENU"
            return

        if self.state == "FLIGHT" and self.sim:
            sim = self.sim
            if sim.ended:
                if key == pygame.K_RETURN:
                    self.state = "HANGAR" if not sim.fixed_mode else "MENU"
                    self.sim = None
                return

            if key == pygame.K_ESCAPE:
                if sim.cfg["allow_pause"]:
                    sim.paused = not sim.paused
                else:
                    self.irl_no_pause_timer = 2.4
                    self.sound.play_sfx("alarm")
                    sim.set_alert("PAUSE PROHIBITED IN IRL MODE — 74-MIN NON-STOP!", 2.4)
                return

            if sim.paused:
                return

            if key in (pygame.K_w, pygame.K_UP):
                sim.issue_order("alt_delta", "CLIMB +2,000 FT", 2000.0)
            elif key in (pygame.K_s, pygame.K_DOWN):
                sim.issue_order("alt_delta", "DESCEND -2,000 FT", -2000.0)
            elif key in (pygame.K_d, pygame.K_RIGHT):
                sim.issue_order("throttle_delta", "THROTTLE +15%", 0.15)
            elif key in (pygame.K_a, pygame.K_LEFT):
                sim.issue_order("throttle_delta", "THROTTLE -15%", -0.15)
            elif key == pygame.K_x:
                new_thr = 1.35 if sim.throttle < 1.15 else 1.00
                sim.issue_order("throttle_set", f"THROTTLE {int(new_thr * 100)}%", new_thr)
            elif key == pygame.K_2 and "auto_shutters" not in sim.modules:
                sim.issue_order("shutters", "TOGGLE OPTICS")
            elif key == pygame.K_c and "cryo_cool" in sim.modules:
                sim.issue_order("cryo", "TOGGLE CRYO")
            elif key == pygame.K_h and "water_inj" in sim.modules:
                sim.issue_order("water_inj", "TOGGLE H2O INJ")
            elif key == pygame.K_SPACE and "jato" in sim.modules:
                sim.issue_order("jato", "FIRE JATO")
            elif key == pygame.K_l:
                sim.issue_order("land", "LANDING ORDER")

    def _handle_click(self, pos: Tuple[int, int]) -> None:
        if self.state == "MENU":
            for mode, rect in self._menu_mode_rects().items():
                if rect.collidepoint(pos):
                    self.selected_mode = mode
                    return
            btns = self._menu_action_rects()
            if btns["launch"].collidepoint(pos):
                self._start_flight(self.selected_mode)
            elif btns["hangar"].collidepoint(pos):
                self.state = "HANGAR"
            elif btns["gdd"].collidepoint(pos):
                self.state = "GDD"
            elif btns["audio"].collidepoint(pos):
                self.save.audio_enabled = self.sound.toggle()
                self.save.save()
            elif btns["reset"].collidepoint(pos):
                if self.reset_confirm_timer > 0:
                    self.save.reset()
                    self.reset_confirm_timer = 0.0
                else:
                    self.reset_confirm_timer = 3.0
            return

        if self.state == "GDD":
            if pygame.Rect(SCREEN_W - 180, 22, 140, 36).collidepoint(pos):
                self.state = "MENU"
            return

        if self.state == "HANGAR":
            self._handle_hangar_click(pos)
            return

        if self.state == "FLIGHT" and self.sim:
            self._handle_flight_click(pos)

    # --------------------------------------------------------------------------
    # MENU
    # --------------------------------------------------------------------------
    def _menu_mode_rects(self) -> Dict[GameMode, pygame.Rect]:
        return {
            GameMode.ARCADE: pygame.Rect(64, 232, 366, 260),
            GameMode.REALISM: pygame.Rect(457, 232, 366, 260),
            GameMode.IRL: pygame.Rect(850, 232, 366, 260),
        }

    def _menu_action_rects(self) -> Dict[str, pygame.Rect]:
        return {
            "launch": pygame.Rect(64, 526, 366, 56),
            "hangar": pygame.Rect(457, 526, 366, 56),
            "gdd": pygame.Rect(850, 526, 366, 56),
            "audio": pygame.Rect(64, 602, 230, 40),
            "reset": pygame.Rect(986, 602, 230, 40),
        }

    def _draw_menu(self, mouse_pos: Tuple[int, int]) -> None:
        self.screen.fill(BG_DARK)
        cx, cy = 970, 128
        p = 1.0 + 0.08 * self.sound.beat_pulse
        pygame.draw.circle(self.screen, (48, 22, 85), (cx, cy), int(76 * p))
        pygame.draw.circle(self.screen, ACCENT_PURPLE, (cx, cy), int(54 * p), 2)
        pygame.draw.circle(self.screen, BG_DARK, (cx, cy), 45)
        fx = 120 + ((self.menu_bg_time * 165.0) % 1080)
        fy = 120 + math.sin(self.menu_bg_time * 2.0) * 8.0
        pygame.draw.polygon(self.screen, (195, 65, 255), [(fx + 48, fy), (fx - 38, fy - 14), (fx - 46, fy), (fx - 38, fy + 10)])

        draw_text(self.screen, self.ui.f_xl, "ECLIPSE CHASE: CONCORDE", 64, 48, TEXT_WHITE)
        draw_text(self.screen, self.ui.f_md, "1973 SUPERSONIC COMMAND SIMULATOR  //  HARDTEKK EDITION", 64, 94, ACCENT_CYAN)
        draw_text(self.screen, self.ui.f_sm,
                  f"VAULT: {fmt_money(self.save.cash)}   |   UNSOLD: {self.save.unsold_gb:.1f} GB   |   TREES: {self.save.total_tree_levels()}/{self.save.max_tree_levels()}   |   MODULES: {len(self.save.modules)}/12",
                  64, 148, ACCENT_AMBER)

        for mode, rect in self._menu_mode_rects().items():
            cfg = MODE_CONFIG[mode]
            sel = (mode == self.selected_mode)
            col = cfg["color"]
            draw_panel(self.screen, rect, border_col=col if sel else PANEL_BORDER,
                       bg_col=lerp_color(PANEL_BG, col, 0.14 if sel else 0.03), radius=8)
            if sel:
                pygame.draw.rect(self.screen, col, rect, 2, border_radius=8)
            draw_text(self.screen, self.ui.f_lg, cfg["title"], rect.x + 18, rect.y + 18, col)
            draw_text(self.screen, self.ui.f_md, cfg["subtitle"], rect.x + 18, rect.y + 48, TEXT_WHITE)

            words, lines, cur = cfg["desc"].split(), [], ""
            for w in words:
                if len(cur + " " + w) > 38:
                    lines.append(cur)
                    cur = w
                else:
                    cur = (cur + " " + w).strip()
            if cur:
                lines.append(cur)
            for i, ln in enumerate(lines):
                draw_text(self.screen, self.ui.f_sm, ln, rect.x + 18, rect.y + 84 + i * 20, TEXT_DIM)

            best = self.save.best_time.get(mode.value, 0.0)
            done = mode.value in self.save.completed_modes
            draw_text(self.screen, self.ui.f_sm, "COMPLETED!" if done else f"BEST: {fmt_time(best)}",
                      rect.x + 18, rect.bottom - 58, ACCENT_GREEN if done else ACCENT_AMBER)
            draw_text(self.screen, self.ui.f_xs, "SELECTED" if sel else "CLICK TO SELECT",
                      rect.x + 18, rect.bottom - 30, col if sel else TEXT_DIM)

        btns = self._menu_action_rects()
        draw_button(self.screen, self.ui.f_lg, btns["launch"], f"LAUNCH {MODE_CONFIG[self.selected_mode]['title']}",
                    mouse_pos, active=True, accent=MODE_CONFIG[self.selected_mode]["color"])
        draw_button(self.screen, self.ui.f_lg, btns["hangar"], "HANGAR & UPGRADES", mouse_pos, accent=ACCENT_AMBER)
        draw_button(self.screen, self.ui.f_md, btns["gdd"], "CONTROLS & MANUAL", mouse_pos, accent=ACCENT_CYAN)
        draw_button(self.screen, self.ui.f_sm, btns["audio"], f"AUDIO: {'ON' if self.sound.enabled else 'MUTED'} [M]", mouse_pos, accent=ACCENT_PURPLE)
        draw_button(self.screen, self.ui.f_sm, btns["reset"],
                    "CLICK TO CONFIRM RESET" if self.reset_confirm_timer > 0 else "RESET SAVE",
                    mouse_pos, accent=ACCENT_RED, active=self.reset_confirm_timer > 0)

        for i, val in enumerate(self.sound.spectrum):
            bh = int(val * 34)
            pygame.draw.rect(self.screen, lerp_color(ACCENT_CYAN, ACCENT_PURPLE, i / 13.0), (340 + i * 44, 686 - bh, 32, bh))
        draw_text(self.screen, self.ui.f_xs, f"HARDTEKK: {int(self.sound.bpm)} BPM | PYTHON {sys.version.split()[0]} + PYGAME-CE", 64, 686, TEXT_DIM)

    # --------------------------------------------------------------------------
    # HANGAR (CLEAN 1-BUTTON-PER-TREE + SHIFT+CLICK x5 + 10GB=$10,000 EXCHANGE)
    # --------------------------------------------------------------------------
    def _hangar_buttons(self) -> Dict[str, pygame.Rect]:
        b = {
            "sell_all": pygame.Rect(610, 16, 224, 38),
            "launch": pygame.Rect(850, 16, 224, 38),
            "menu": pygame.Rect(1088, 16, 176, 38),
        }
        for i, t in enumerate(PROGRESSION_TREES):
            b[f"t_{t.key}"] = pygame.Rect(466, 116 + i * 45, 158, 30)
        for i, m in enumerate(MODULES):
            b[f"mod_{m.key}"] = pygame.Rect(656 + (i % 2) * 302, 110 + (i // 2) * 68, 294, 62)
        return b

    def _handle_hangar_click(self, pos: Tuple[int, int]) -> None:
        btns = self._hangar_buttons()
        if btns["menu"].collidepoint(pos):
            self.state = "MENU"
            return
        if btns["launch"].collidepoint(pos):
            self._start_flight(self.selected_mode)
            return
        if btns["sell_all"].collidepoint(pos) and self.save.unsold_gb >= 0.05:
            self.save.cash += int(round(self.save.unsold_gb * 1000.0))  # 10 GB = $10,000
            self.save.unsold_gb = 0.0
            self.sound.play_sfx("radio_ack")
            self.save.save()
            return

        shift = bool(pygame.key.get_mods() & pygame.KMOD_SHIFT)
        for t in PROGRESSION_TREES:
            lv = self.save.trees[t.key]
            if lv < t.max_level and btns[f"t_{t.key}"].collidepoint(pos):
                count = 5 if shift else 1
                bought = 0
                for _ in range(count):
                    cur = self.save.trees[t.key]
                    if cur >= t.max_level:
                        break
                    cost = tree_upgrade_cost(t, cur)
                    if self.save.cash < cost:
                        break
                    self.save.cash -= cost
                    self.save.trees[t.key] += 1
                    bought += 1
                if bought > 0:
                    self.sound.play_sfx("radio_tx")
                    self.save.save()
                return

        for m in MODULES:
            if m.key not in self.save.modules and btns[f"mod_{m.key}"].collidepoint(pos):
                if self.save.cash >= m.cost:
                    self.save.cash -= m.cost
                    self.save.modules.append(m.key)
                    self.sound.play_sfx("jato")
                    self.save.save()
                return

    def _draw_hangar(self, mouse_pos: Tuple[int, int]) -> None:
        self.screen.fill(BG_DARK)
        btns = self._hangar_buttons()

        draw_panel(self.screen, pygame.Rect(14, 10, 1252, 50))
        draw_text(self.screen, self.ui.f_lg, "HANGAR // CONCORDE 001", 26, 14, ACCENT_CYAN)
        draw_text(self.screen, self.ui.f_md, f"CASH: {fmt_money(self.save.cash)}   |   VAULT: {self.save.unsold_gb:.1f} GB",
                  26, 38, ACCENT_AMBER)

        all_cash = int(round(self.save.unsold_gb * 1000.0))
        draw_button(self.screen, self.ui.f_xs, btns["sell_all"], f"SELL DATA (+{fmt_money(all_cash)})",
                    mouse_pos, enabled=self.save.unsold_gb >= 0.05, accent=ACCENT_GREEN, sub_label="RATE: 10 GB = $10,000")
        draw_button(self.screen, self.ui.f_md, btns["launch"], f"LAUNCH {MODE_CONFIG[self.selected_mode]['title']}",
                    mouse_pos, active=True, accent=MODE_CONFIG[self.selected_mode]["color"])
        draw_button(self.screen, self.ui.f_md, btns["menu"], "MENU [ESC]", mouse_pos, accent=ACCENT_CYAN)

        draw_panel(self.screen, pygame.Rect(14, 70, 622, 638))
        draw_text(self.screen, self.ui.f_md,
                  f"13 TREES ({self.save.total_tree_levels()}/{self.save.max_tree_levels()})  —  CLICK: +1  |  SHIFT+CLICK: +5",
                  26, 80, ACCENT_AMBER)

        for i, t in enumerate(PROGRESSION_TREES):
            ry = 110 + i * 45
            row_r = pygame.Rect(22, ry, 606, 42)
            draw_panel(self.screen, row_r, border_col=(34, 46, 62), bg_col=(13, 18, 26))
            lv = self.save.trees[t.key]
            draw_text(self.screen, self.ui.f_sm, t.name, row_r.x + 8, row_r.y + 4, TEXT_WHITE)
            draw_text(self.screen, self.ui.f_xs, t.summary, row_r.x + 8, row_r.y + 22, TEXT_DIM)

            bar_r = pygame.Rect(322, ry + 19, 130, 12)
            pygame.draw.rect(self.screen, (25, 34, 48), bar_r)
            pygame.draw.rect(self.screen, ACCENT_CYAN, (bar_r.x, bar_r.y, int(bar_r.w * (lv / t.max_level)), bar_r.h))
            draw_text(self.screen, self.ui.f_xs, f"Lv {lv}/{t.max_level}", 387, ry + 4, ACCENT_CYAN, "center")

            if lv < t.max_level:
                c1 = tree_upgrade_cost(t, lv)
                draw_button(self.screen, self.ui.f_xs, btns[f"t_{t.key}"], f"UPGRADE {fmt_money(c1)}", mouse_pos,
                            enabled=self.save.cash >= c1, accent=ACCENT_GREEN)
            else:
                draw_text(self.screen, self.ui.f_sm, "MAXED", 545, ry + 12, ACCENT_GREEN, "center")

        draw_panel(self.screen, pygame.Rect(646, 70, 620, 638))
        draw_text(self.screen, self.ui.f_md, f"12 SPECIALIZED MODULES ({len(self.save.modules)}/12 INSTALLED)", 658, 80, ACCENT_PURPLE)

        for m in MODULES:
            r = btns[f"mod_{m.key}"]
            owned = m.key in self.save.modules
            can_buy = (not owned) and (self.save.cash >= m.cost)
            hovered = r.collidepoint(mouse_pos)
            bd = ACCENT_GREEN if owned else (ACCENT_AMBER if (can_buy and hovered) else PANEL_BORDER)
            bg = (14, 30, 24) if owned else (PANEL_BG_ALT if hovered else (13, 18, 26))
            draw_panel(self.screen, r, border_col=bd, bg_col=bg)
            draw_text(self.screen, self.ui.f_xs, m.name, r.x + 8, r.y + 5, TEXT_WHITE if owned or can_buy else TEXT_DIM)
            draw_text(self.screen, self.ui.f_xs, "INSTALLED" if owned else fmt_money(m.cost), r.right - 8, r.y + 5,
                      ACCENT_GREEN if owned else (ACCENT_AMBER if can_buy else ACCENT_RED), "topright")
            words, l1, l2 = m.desc.split(), "", ""
            for w in words:
                if len(l1 + " " + w) <= 44:
                    l1 = (l1 + " " + w).strip()
                else:
                    l2 = (l2 + " " + w).strip()
            draw_text(self.screen, self.ui.f_xs, l1, r.x + 8, r.y + 24, TEXT_DIM)
            if l2:
                draw_text(self.screen, self.ui.f_xs, l2[:46], r.x + 8, r.y + 39, TEXT_DIM)

        prev = pygame.Rect(656, 526, 600, 170)
        draw_panel(self.screen, prev, border_col=(40, 56, 78), bg_col=(11, 15, 22))
        draw_text(self.screen, self.ui.f_sm, "PROJECTED PERFORMANCE & RISK ECONOMICS", prev.x + 12, prev.y + 10, ACCENT_CYAN)
        net_lag = max(0.15, 2.80 * (1.0 - (self.save.trees["internet"] / 50.0) * 0.94))
        max_m = 1.62 + 0.50 * (self.save.trees["fuse_aero"] * 0.011 + self.save.trees["nose_aero"] * 0.012 + self.save.trees["wing_aero"] * 0.008 + self.save.trees["vstab_aero"] * 0.006 + self.save.trees["cockpit_aero"] * 0.007) + (0.10 if "vg_wings" in self.save.modules else 0.0)
        nose_tmo = 127.0 + self.save.trees["nose_dur"] * 1.45
        gb_rate = (1.65 + self.save.trees["data_unit"] * 0.24) * (1.45 if "corona_filter" in self.save.modules else 1.0) * 1.35

        for idx, st in enumerate([
            f"MAX CRUISE: Mach {min(2.42, max_m):.2f}",
            f"REALISM RADIO LAG: {net_lag:.2f}s (ARCADE: 0.00s)",
            f"NOSE THERMAL LIMIT: {int(nose_tmo)} °C",
            f"TOTALITY CAPTURE: {gb_rate:.2f} GB/min",
        ]):
            draw_text(self.screen, self.ui.f_sm, st, prev.x + 14 + (idx % 2) * 290, prev.y + 42 + (idx // 2) * 28, TEXT_WHITE)
        draw_text(self.screen, self.ui.f_xs, "10 GB = $10,000  |  Landing Order saves 100% GB  |  Crash loses 50% (-50%)",
                  prev.x + 14, prev.bottom - 34, ACCENT_AMBER)

    # --------------------------------------------------------------------------
    # MANUAL / BRIEFING
    # --------------------------------------------------------------------------
    def _draw_gdd_help(self, mouse_pos: Tuple[int, int]) -> None:
        self.screen.fill(BG_DARK)
        draw_panel(self.screen, pygame.Rect(24, 16, SCREEN_W - 48, SCREEN_H - 32))
        draw_text(self.screen, self.ui.f_lg, "ECLIPSE CHASE: CONCORDE — SIMPLE CONTROLS & GDD RULES", 44, 30, ACCENT_CYAN)
        draw_button(self.screen, self.ui.f_md, pygame.Rect(SCREEN_W - 180, 22, 140, 36), "BACK [ESC]", mouse_pos, accent=ACCENT_AMBER)

        lines = [
            ("SIMPLE CONTROLS (NO BUTTON BLOAT):", ACCENT_GREEN),
            ("  - Throttle: Click/drag the Throttle bar (or press A/D, Left/Right, X for Max Afterburner).", TEXT_WHITE),
            ("  - Altitude: Click/drag the Target Altitude bar (or press W/S, Up/Down). Stay inside 50k-60k ft!", TEXT_WHITE),
            ("  - Tactical Systems: Only active tools appear (2: Optics if manual, SPACE: JATO, C: Cryo, H: H2O).", TEXT_WHITE),
            ("  - Landing Order: Click [LAND] in the top bar or press [L] to touch down safely with 100% data!", TEXT_WHITE),
            ("", TEXT_WHITE),
            ("GAME MODES:", ACCENT_AMBER),
            ("  - ARCADE (30-min): Instant orders (0s cooldown!), simplified wear, no heat detachment, Pause OK.", ACCENT_CYAN),
            ("  - REALISM (60-min): Radio signal latency, Mach 2+ PURPLE overheating, physical part detachment.", ACCENT_AMBER),
            ("  - IRL MODE (74-min): True 1:1 1973 flight, fixed mid-tier Concorde, Realism rules, NO PAUSING.", ACCENT_PURPLE),
            ("", TEXT_WHITE),
            ("WEAR & TEAR + 7-COLOR DAMAGE MAP:", ACCENT_AMBER),
            ("  - Supersonic friction, turbulence, and sunlight (outside Totality) wear down components.", TEXT_WHITE),
            ("  - Schematic Colors: White (OK), Yellow (Minor), Orange (Damaged), Red (Severe), Dark Red (Critical),", TEXT_WHITE),
            ("    Black (Detached), Purple (Critical Overheating — Realism & IRL only).", ACCENT_PURPLE),
            ("  - Above Mach 2.0, the nose glows red-to-purple. Detached parts tumble away & alter physics!", TEXT_WHITE),
        ]
        y = 84
        for txt, col in lines:
            draw_text(self.screen, self.ui.f_sm, txt, 44, y, col)
            y += 29

    # --------------------------------------------------------------------------
    # ACTIVE FLIGHT
    # --------------------------------------------------------------------------
    def _top_bar_buttons(self, sim: ConcordeSim) -> Dict[str, pygame.Rect]:
        return {
            "sim_rate": pygame.Rect(820, 8, 92, 30),
            "audio": pygame.Rect(918, 8, 92, 30),
            "pause": pygame.Rect(1016, 8, 108, 30),
            "land": pygame.Rect(1132, 8, 130, 30),
        }

    def _handle_flight_click(self, pos: Tuple[int, int]) -> None:
        sim = self.sim
        if not sim:
            return

        if sim.ended:
            if pygame.Rect(SCREEN_W // 2 - 230, 515, 210, 48).collidepoint(pos):
                self.state = "HANGAR"
                self.sim = None
            elif pygame.Rect(SCREEN_W // 2 + 20, 515, 210, 48).collidepoint(pos):
                self.state = "MENU"
                self.sim = None
            return

        if sim.paused:
            if pygame.Rect(SCREEN_W // 2 - 140, 310, 280, 44).collidepoint(pos):
                sim.paused = False
            elif pygame.Rect(SCREEN_W // 2 - 140, 368, 280, 44).collidepoint(pos):
                sim.paused = False
                sim.issue_order("land", "LANDING ORDER")
            elif pygame.Rect(SCREEN_W // 2 - 140, 426, 280, 44).collidepoint(pos):
                self.state = "MENU"
                self.sim = None
            return

        # Sliders (click or start drag)
        if SLIDER_THR_RECT.inflate(0, 12).collidepoint(pos):
            self.dragging_slider = "thr"
            self._apply_slider_drag(pos, is_release=False)
            return
        if SLIDER_ALT_RECT.inflate(0, 12).collidepoint(pos):
            self.dragging_slider = "alt"
            self._apply_slider_drag(pos, is_release=False)
            return

        # Top Bar Controls
        tbtns = self._top_bar_buttons(sim)
        if tbtns["audio"].collidepoint(pos):
            self.save.audio_enabled = self.sound.toggle()
            self.save.save()
            return
        if tbtns["sim_rate"].collidepoint(pos):
            if sim.cfg["allow_sim_rate"]:
                rates = [1, 2, 4]
                sim.sim_rate = rates[(rates.index(sim.sim_rate) + 1) % len(rates)]
            else:
                sim.set_alert("SIM RATE LOCKED AT 1x IN IRL MODE!", 2.0)
            return
        if tbtns["pause"].collidepoint(pos):
            if sim.cfg["allow_pause"]:
                sim.paused = True
            else:
                self.irl_no_pause_timer = 2.4
                self.sound.play_sfx("alarm")
                sim.set_alert("PAUSE PROHIBITED IN IRL MODE!", 2.4)
            return
        if tbtns["land"].collidepoint(pos):
            sim.issue_order("land", "LANDING ORDER")
            return

        # Tactical Buttons
        for bid, rect, _, _, _, _ in get_tactical_buttons(sim):
            if rect.collidepoint(pos):
                if bid == "shutters":
                    sim.issue_order("shutters", "TOGGLE OPTICS")
                elif bid == "jato":
                    sim.issue_order("jato", "FIRE JATO")
                elif bid == "cryo":
                    sim.issue_order("cryo", "TOGGLE CRYO")
                elif bid == "water_inj":
                    sim.issue_order("water_inj", "TOGGLE H2O INJ")
                return

    def _draw_flight(self, mouse_pos: Tuple[int, int], fps_now: float) -> None:
        sim = self.sim
        if not sim:
            return
        self.screen.fill(BG_DARK)

        # Top Bar
        draw_panel(self.screen, pygame.Rect(14, 4, 1252, 38))
        mcol = sim.cfg["color"]
        draw_text(self.screen, self.ui.f_md, sim.cfg["title"], 26, 13, mcol)
        draw_text(self.screen, self.ui.f_md, f"{fmt_time(sim.elapsed_s)} / {fmt_time(sim.duration_s)}", 185, 13, TEXT_WHITE)

        prog_r = pygame.Rect(345, 14, 340, 16)
        pygame.draw.rect(self.screen, (22, 30, 44), prog_r, border_radius=4)
        frac = clamp(sim.elapsed_s / sim.duration_s, 0.0, 1.0)
        pygame.draw.rect(self.screen, mcol, (prog_r.x, prog_r.y, max(0, int(prog_r.w * frac)), prog_r.h), border_radius=4)
        draw_text(self.screen, self.ui.f_xs, f"ROUTE {int(frac * 100)}%  |  {int(sim.distance_km)} KM", prog_r.centerx, prog_r.centery, TEXT_WHITE, "center")
        draw_text(self.screen, self.ui.f_xs, f"FPS {int(round(fps_now))}", 750, 16, ACCENT_GREEN)

        tbtns = self._top_bar_buttons(sim)
        draw_button(self.screen, self.ui.f_xs, tbtns["sim_rate"],
                    f"SIM {sim.sim_rate}x" if sim.cfg["allow_sim_rate"] else "1x LOCK",
                    mouse_pos, enabled=sim.cfg["allow_sim_rate"], active=sim.sim_rate > 1, accent=ACCENT_AMBER)
        draw_button(self.screen, self.ui.f_xs, tbtns["audio"],
                    f"SFX {'ON' if self.sound.enabled else 'OFF'}", mouse_pos, accent=ACCENT_PURPLE)
        draw_button(self.screen, self.ui.f_xs, tbtns["pause"],
                    "PAUSE [ESC]" if sim.cfg["allow_pause"] else "NO PAUSE",
                    mouse_pos, active=(not sim.cfg["allow_pause"] and self.irl_no_pause_timer > 0),
                    accent=ACCENT_CYAN if sim.cfg["allow_pause"] else ACCENT_RED)
        draw_button(self.screen, self.ui.f_xs, tbtns["land"],
                    "LANDING..." if sim.landing_ordered else "LAND [L] 100%",
                    mouse_pos, enabled=not sim.landing_ordered, active=sim.landing_ordered, accent=ACCENT_GREEN)

        render_side_viewport(self.screen, sim, self.ui, self.sound, pygame.Rect(14, 48, 872, 468))
        render_right_sidebar(self.screen, sim, self.ui, pygame.Rect(896, 48, 370, 468))
        render_bottom_console(self.screen, sim, self.ui, mouse_pos)

        if sim.paused and not sim.ended:
            ov = pygame.Surface((SCREEN_W, SCREEN_H), pygame.SRCALPHA)
            ov.fill((6, 9, 14, 185))
            self.screen.blit(ov, (0, 0))
            box = pygame.Rect(SCREEN_W // 2 - 200, 220, 400, 280)
            draw_panel(self.screen, box, border_col=ACCENT_CYAN, bg_col=PANEL_BG)
            draw_text(self.screen, self.ui.f_xl, "PAUSED", box.centerx, box.y + 38, ACCENT_CYAN, "center")
            draw_button(self.screen, self.ui.f_md, pygame.Rect(SCREEN_W // 2 - 140, 310, 280, 44), "RESUME [ESC]", mouse_pos, active=True)
            draw_button(self.screen, self.ui.f_md, pygame.Rect(SCREEN_W // 2 - 140, 368, 280, 44), "LAND SAFELY (100% DATA)", mouse_pos, accent=ACCENT_GREEN)
            draw_button(self.screen, self.ui.f_md, pygame.Rect(SCREEN_W // 2 - 140, 426, 280, 44), "ABORT TO MENU", mouse_pos, accent=ACCENT_RED)

        if sim.ended and sim.debrief:
            d = sim.debrief
            ov = pygame.Surface((SCREEN_W, SCREEN_H), pygame.SRCALPHA)
            ov.fill((6, 8, 14, 205))
            self.screen.blit(ov, (0, 0))
            box = pygame.Rect(SCREEN_W // 2 - 310, 120, 620, 470)
            col = ACCENT_GREEN if d.outcome in ("LANDED", "COMPLETED") else ACCENT_RED
            draw_panel(self.screen, box, border_col=col, bg_col=PANEL_BG, radius=8)
            title = {"COMPLETED": "ECLIPSE ROUTE COMPLETED!", "LANDED": "SAFE LANDING EXECUTED", "CRASHED": "AIRCRAFT LOST — CRASH"}[d.outcome]
            draw_text(self.screen, self.ui.f_xl, title, box.centerx, box.y + 40, col, "center")
            draw_text(self.screen, self.ui.f_sm, d.reason, box.centerx, box.y + 76, TEXT_WHITE, "center")

            rows = [
                ("FLIGHT TIME:", f"{fmt_time(d.duration_s)} / {fmt_time(sim.duration_s)}" + ("  (RECORD!)" if d.new_record else ""), ACCENT_CYAN),
                ("RAW DATA COLLECTED:", f"{d.raw_gb:.2f} GB", TEXT_WHITE),
                ("REAL-TIME DOWNLINK:", f"{d.secured_downlink_gb:.2f} GB (100% SAFE)", ACCENT_CYAN),
                ("CRASH DATA LOSS (-50%):", f"-{d.lost_gb:.2f} GB" if d.lost_gb > 0 else "0.00 GB (100% KEPT)", ACCENT_RED if d.lost_gb > 0 else ACCENT_GREEN),
                ("BLACK BOX SALVAGE:", f"+{d.black_box_saved_gb:.2f} GB" if d.black_box_saved_gb > 0 else "N/A", ACCENT_PURPLE),
                ("ADDED TO HANGAR VAULT:", f"+{d.retained_gb:.2f} GB ({fmt_money(d.retained_gb * 1000)})", ACCENT_AMBER),
                ("COMPLETION BONUS:", fmt_money(d.bonus_cash), ACCENT_GREEN),
            ]
            ry = box.y + 125
            for lbl, val, rcol in rows:
                draw_text(self.screen, self.ui.f_sm, lbl, box.x + 42, ry, TEXT_DIM)
                draw_text(self.screen, self.ui.f_md, val, box.right - 42, ry - 2, rcol, "topright")
                ry += 36

            draw_button(self.screen, self.ui.f_md, pygame.Rect(SCREEN_W // 2 - 230, 515, 210, 48), "HANGAR (SELL & UPGRADE)", mouse_pos, active=True, accent=ACCENT_AMBER)
            draw_button(self.screen, self.ui.f_md, pygame.Rect(SCREEN_W // 2 + 20, 515, 210, 48), "MAIN MENU [ENTER]", mouse_pos, accent=ACCENT_CYAN)


def main() -> None:
    app = GameApp()
    app.run()


if __name__ == "__main__":
    main()
