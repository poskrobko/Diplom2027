"""Вычисление набора флагов: редакция из shared/features.json + переопределения FEATURE_<ИМЯ>."""

from app.config import get_settings, read_env_overrides
from app.shared_data import features_file

_TRUE = {"1", "true", "yes", "on"}
_FALSE = {"0", "false", "no", "off"}


def feature_flags(edition: str | None = None, overrides: dict[str, str] | None = None) -> dict[str, bool]:
    data = features_file()
    edition = edition or get_settings().edition
    enabled = set(data["editions"].get(edition, []))
    flags = {name: name in enabled for name in data["features"]}
    env = read_env_overrides() if overrides is None else overrides
    for name in flags:
        raw = env.get(f"FEATURE_{name.upper()}")
        if raw is None:
            continue
        value = raw.strip().lower()
        if value in _TRUE:
            flags[name] = True
        elif value in _FALSE:
            flags[name] = False
    return flags


def is_enabled(flag: str) -> bool:
    return feature_flags().get(flag, False)
