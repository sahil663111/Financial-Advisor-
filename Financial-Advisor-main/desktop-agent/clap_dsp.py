"""Portable Double-Clap Transient DSP Detector for the Windows Desktop Companion."""
import math
from typing import Optional


class DesktopDoubleClapDetector:
    def __init__(
        self,
        sensitivity: float = 0.65,
        min_clap_interval_ms: int = 140,
        max_clap_interval_ms: int = 750,
        cooldown_ms: int = 2000,
        debounce_ms: int = 115,
        max_transient_duration_ms: int = 135,
    ) -> None:
        self.sensitivity = max(0.1, min(1.0, sensitivity))
        self.min_clap_interval_ms = min_clap_interval_ms
        self.max_clap_interval_ms = max_clap_interval_ms
        self.cooldown_ms = cooldown_ms
        self.debounce_ms = debounce_ms
        self.max_transient_duration_ms = max_transient_duration_ms
        self.noise_floor = 0.004
        self.state = "ARMED_IDLE"
        self.first_clap_ms: Optional[float] = None
        self.last_transient_ms = -10_000.0
        self.last_wake_ms = -10_000.0
        self.attack_start_ms: Optional[float] = None
        self.max_peak = 0.0
        self.max_crest = 1.0
        self.sustained_rejected = False
        self.gated = False

    def reset(self) -> None:
        self.state = "ARMED_IDLE"
        self.first_clap_ms = None
        self.attack_start_ms = None
        self.sustained_rejected = False

    def process_frame(self, samples: list[float], timestamp_ms: float) -> bool:
        n = len(samples) or 1
        sum_sq = sum(x * x for x in samples)
        peak = max((abs(x) for x in samples), default=0.0)
        rms = math.sqrt(sum_sq / n)
        crest = peak / rms if rms > 1e-6 else 1.0

        if self.state == "FIRST_CLAP" and self.first_clap_ms is not None:
            if timestamp_ms - self.first_clap_ms > self.max_clap_interval_ms:
                self.state = "ARMED_IDLE"
                self.first_clap_ms = None

        snr_db = 20.0 * math.log10((rms + 1e-6) / (self.noise_floor + 1e-6))
        snr_thresh = 20.0 - self.sensitivity * 12.0
        min_peak = max(0.008, 0.047 - self.sensitivity * 0.039)
        is_high = snr_db >= snr_thresh and peak >= min_peak

        if self.gated or (timestamp_ms - self.last_wake_ms < self.cooldown_ms):
            if not is_high:
                self.noise_floor = max(0.001, 0.96 * self.noise_floor + 0.04 * rms)
            return False

        wake = False
        if is_high:
            if self.attack_start_ms is None:
                self.attack_start_ms = timestamp_ms
                self.max_peak = peak
                self.max_crest = crest
                self.sustained_rejected = False
            else:
                self.max_peak = max(self.max_peak, peak)
                self.max_crest = max(self.max_crest, crest)
                if timestamp_ms - self.attack_start_ms > self.max_transient_duration_ms:
                    self.sustained_rejected = True
        else:
            if self.attack_start_ms is not None:
                ev_ts = self.attack_start_ms
                dur = timestamp_ms - ev_ts
                self.attack_start_ms = None
                if (
                    not self.sustained_rejected
                    and dur <= self.max_transient_duration_ms
                    and self.max_crest >= 1.9
                    and ev_ts - self.last_transient_ms >= self.debounce_ms
                ):
                    self.last_transient_ms = ev_ts
                    if self.state == "ARMED_IDLE":
                        self.state = "FIRST_CLAP"
                        self.first_clap_ms = ev_ts
                    elif self.first_clap_ms is not None:
                        gap = ev_ts - self.first_clap_ms
                        if self.min_clap_interval_ms <= gap <= self.max_clap_interval_ms:
                            wake = True
                            self.last_wake_ms = timestamp_ms
                            self.reset()
                        elif gap < self.min_clap_interval_ms:
                            self.reset()
                        else:
                            self.first_clap_ms = ev_ts
            self.noise_floor = max(0.001, 0.95 * self.noise_floor + 0.05 * rms)
        return wake
