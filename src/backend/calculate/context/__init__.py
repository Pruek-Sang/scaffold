# Context injectors for SCAFFOLD Electrical Calculation Engine
#
# Context injectors are POST-processing modules that modify calculation
# results based on site conditions. They run AFTER core calculations and
# BEFORE final result assembly.
#
# References:
#   NEC NFPA 70 — National Electrical Code
#   IEC 60364 — Low-voltage electrical installations
#   วสท. 2564 — มาตรฐานการติดตั้งทางไฟฟ้าสำหรับประเทศไทย

from .derating_injector import DeratingInjector
from .input_sanitizer import InputSanitizer
from .ka_rating_injector import KaRatingInjector
from .ng_link_injector import NgLinkInjector
from .phase_balance import PhaseBalanceInjector

__all__ = [
    "DeratingInjector",
    "InputSanitizer",
    "KaRatingInjector",
    "NgLinkInjector",
    "PhaseBalanceInjector",
]
