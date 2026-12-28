from configuration import DEFAULTS, resolve_serial
from copy import deepcopy


def test_default_serial_simulates_without_hardware():
    assert resolve_serial(DEFAULTS) == (None, True)


def test_explicit_port_enables_hardware():
    assert resolve_serial(DEFAULTS, "COM7") == ("COM7", False)


def test_simulate_flag_overrides_real_port():
    assert resolve_serial(DEFAULTS, "COM7", True) == (None, True)


def test_user_local_config_can_enable_serial():
    cfg = deepcopy(DEFAULTS)
    cfg["serial"].update(port="COM7", simulate=False)
    assert resolve_serial(cfg) == ("COM7", False)
