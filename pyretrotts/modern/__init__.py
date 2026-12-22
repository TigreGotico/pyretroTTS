"""Experimental engine that generates synthesis parameters from IPA features.

    from pyretrotts.modern import ModernTalkEngine
    ModernTalkEngine().say_ipa("ˈkaʎe", path="calle.wav")

See docs/modern-engines.md.
"""
from .talk import ModernTalkEngine

__all__ = ["ModernTalkEngine"]
