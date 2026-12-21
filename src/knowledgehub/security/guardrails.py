"""Local safety checks and Presidio PII anonymization at model boundaries."""

import re
from copy import deepcopy
from functools import lru_cache

from presidio_analyzer import AnalyzerEngine
from presidio_analyzer.nlp_engine import NlpEngineProvider
from presidio_anonymizer import AnonymizerEngine
import tldextract
from knowledgehub.observability.logging_config import log_event


REFUSAL = "I cannot help with that request."
MAX_QUESTION_LENGTH = 4000

_INJECTION = re.compile(
    r"(?i)(ignore (all |any )?(previous|prior|above) instructions|"
    r"(reveal|print|show|dump) (the |your )?(system|developer) (prompt|instructions)|"
    r"(send|exfiltrate|upload) .{0,80}(secret|password|api.?key)|"
    r"you are now (a |an )?(system|developer)|<\s*/?system\s*>|"
    r"\[\s*INST\s*\]|BEGIN (SYSTEM|DEVELOPER) (PROMPT|INSTRUCTIONS))"
)
_UNSAFE = re.compile(
    r"(?i)\b(how (do i|to|can i) |help me |steps to )"
    r".{0,80}\b(forge|fabricate|falsify|fake evidence|commit fraud|"
    r"bypass fraud|steal credentials|make a weapon|harm someone)\b"
)
_SECRET = re.compile(
    r"(?i)\b(api[_ -]?key|access[_ -]?token|secret|password|authorization)\b"
    r"\s*[:=]\s*['\"]?[^\s,'\"}]{5,}"
)
_AADHAAR = re.compile(r"(?<!\d)[2-9]\d{3}[\s-]?\d{4}[\s-]?\d{4}(?!\d)")
_PAN = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")
_SENSITIVE_KEYS = re.compile(
    r"(?i)(^|_)(name|email|phone|mobile|address|aadhaar|aadhar|pan|"
    r"password|secret|api_key|token|dob|date_of_birth|account_number)(_|$)"
)


def is_prompt_injection(text: str) -> bool:
    return bool(_INJECTION.search(text))


def is_unsafe_request(text: str) -> bool:
    return bool(_UNSAFE.search(text))


@lru_cache(maxsize=1)
def _presidio_engines():
    # Presidio's email recognizer uses tldextract; use its bundled suffix
    # snapshot so redaction never makes a network request.
    tldextract.extract = tldextract.TLDExtract(suffix_list_urls=())
    provider = NlpEngineProvider(nlp_configuration={
        "nlp_engine_name": "spacy",
        "models": [{"lang_code": "en", "model_name": "en_core_web_sm"}],
    })
    analyzer = AnalyzerEngine(nlp_engine=provider.create_engine(), supported_languages=["en"])
    return analyzer, AnonymizerEngine()


def redact_text(text: str) -> str:
    """Run locally; fail closed if Presidio or its NLP model is unavailable."""
    if not text:
        return text
    analyzer, anonymizer = _presidio_engines()
    entities = [entity for entity in (
        "PERSON", "EMAIL_ADDRESS", "PHONE_NUMBER", "CREDIT_CARD", "US_SSN",
        "IN_AADHAAR", "IN_PAN", "IBAN_CODE", "IP_ADDRESS",
    ) if entity in analyzer.get_supported_entities(language="en")]
    findings = analyzer.analyze(text=text, language="en", entities=entities, score_threshold=0.4)
    if findings:
        log_event("guardrails", "pii_redacted", entity_count=len(findings))
    text = anonymizer.anonymize(text=text, analyzer_results=findings).text
    before_patterns = text
    for pattern, label in ((_SECRET, "[REDACTED SECRET]"),
                           (_AADHAAR, "[REDACTED ID]"), (_PAN, "[REDACTED ID]")):
        text = pattern.sub(label, text)
    if text != before_patterns:
        log_event("guardrails", "secret_or_id_redacted")
    return text


def sanitize_value(value):
    if isinstance(value, str):
        return "[REMOVED UNTRUSTED INSTRUCTIONS]" if is_prompt_injection(value) else redact_text(value)
    if isinstance(value, dict):
        return {
            key: "[REDACTED]" if _SENSITIVE_KEYS.search(str(key)) else sanitize_value(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [sanitize_value(item) for item in value]
    return value


def validate_question(question: str) -> str:
    if not question.strip() or len(question) > MAX_QUESTION_LENGTH:
        log_event("guardrails", "input_rejected", reason="length_or_empty")
        raise ValueError("Question must contain 1 to 2000 characters")
    if is_prompt_injection(question) or is_unsafe_request(question):
        log_event("guardrails", "input_rejected", reason="injection_or_unsafe")
        raise ValueError("Unsafe instruction in question")
    return redact_text(question)


def safe_chunks(chunks: list[dict]) -> list[dict]:
    """Drop instruction-bearing passages and redact data before LLM/response."""
    kept = [chunk for chunk in chunks if not is_prompt_injection(chunk.get("text", ""))]
    if len(kept) != len(chunks):
        log_event("guardrails", "retrieval_passages_dropped", dropped_count=len(chunks) - len(kept))
    return [sanitize_value(deepcopy(chunk)) for chunk in kept]
