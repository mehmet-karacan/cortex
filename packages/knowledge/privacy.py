"""Model geçidine gönderilmeden önce denetlenen kişisel veri biçimleri."""
import re


PERSONAL_VALUE = re.compile(
    r"(?i)(?:\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b|"
    r"\b\d{2,4}[-. ]\d{2,4}[-. ]\d{2,4}(?:[-. ]\d{2,4})?\b|\b\d{10,}\b)"
)
