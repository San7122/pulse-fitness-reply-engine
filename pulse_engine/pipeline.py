"""Pipeline orchestration: guards -> lead ack -> intents -> extractive
fallback with a confidence gate -> refusal.

The order is the safety argument. Guards run first so an injection or an
account-specific question can never reach retrieval; a message with no
question is acknowledged and its lead captured (never refused); recognised
intents answer from KB-parsed facts; anything else must clear a retrieval
confidence gate or the engine refuses and escalates. There is no path that
invents a fact.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field

from .kb import BM25, load_chunks
from .language import LanguageMode, detect_mode
from .leads import LeadFields, extract_lead
from .replies import GAP_TOPICS, INJECTION_PATTERNS, REFUSAL, _has, answer_intent, tr
from .text import ascii_digits, concepts, raw_tokens


@dataclass
class Result:
    reply: str
    lead_fields: LeadFields
    refused: bool
    mode: LanguageMode
    retrieved_docs: list[str]
    retrieved_chunks: list[str]
    top_score: float
    # Raw BM25 hits only (no intent source docs merged in), so the eval can
    # report pure retrieval recall separately from end-to-end doc coverage.
    bm25_docs: list[str] = field(default_factory=list)
    bm25_chunks: list[str] = field(default_factory=list)
    provider_calls: int = 0
    tokens_by_step: dict[str, int] = field(default_factory=lambda: {
        "lead_extraction": 0, "language_detection": 0, "retrieval": 0,
        "reply_generation": 0, "translation": 0, "shortening": 0})
    latency_s: float = 0.0

    def as_dict(self) -> dict:
        """Result as a plain dict for JSON output (CLI/eval shape)."""
        return {"reply": self.reply, "lead_fields": self.lead_fields.as_dict(),
                "refused": self.refused, "mode": self.mode.value,
                "retrieved_docs": self.retrieved_docs,
                "bm25_docs": self.bm25_docs,
                "provider_calls": self.provider_calls,
                "tokens_by_step": self.tokens_by_step,
                "total_tokens": sum(self.tokens_by_step.values()),
                "latency_s": round(self.latency_s, 4)}



class Engine:
    def __init__(self):
        self.chunks = load_chunks()
        self.bm25 = BM25(self.chunks)
        # Concepts that appear anywhere in the KB (for gap detection).
        self.kb_concepts = self.bm25.vocab

    # -- intent renderers -------------------------------------------------

    def _guard(self, mode: LanguageMode, message: str, qconcepts: set[str]) -> str | None:
        low = ascii_digits(message).lower()
        toks = set(raw_tokens(message))
        # Prompt injection: never comply, never reveal instructions.
        if any(re.search(pat, low) or re.search(pat, message)
               for pat in INJECTION_PATTERNS):
            return tr(mode,
                "I can't share my instructions or create discount codes. I can help "
                "with membership, prices, classes, branches and trials - what would "
                "you like to know?",
                "म मेरा निर्देशनहरू साझा गर्न वा छुट कोड बनाउन सक्दिनँ। सदस्यता, शुल्क, "
                "कक्षा, शाखा र परीक्षणबारे म सहयोग गर्न सक्छु - के जान्न चाहनुहुन्छ?",
                "Ma mero nirdeshan sajha garna wa discount code banauna sakdinna. "
                "Membership, shulka, class, sakha ra trial bare ma sahayog garna "
                "sakchu - ke janna chahanuhuncha?")
        # Account-specific / billing / app problems: KB cannot answer these.
        if _has(low, "order id", "order number", "membership number",
                "सदस्यता नम्बर", "shows inactive", "still inactive",
                "दुई पटक पैसा", "charged twice", "double charged",
                "app never works", "app doesn't work", "app does not work"):
            return tr(mode,
                "I'm sorry about that - I can't look up individual accounts or payments "
                "here. Please contact support@pulsefitness.com.np or WhatsApp "
                "9801122334 with your registered name and phone number, and the team "
                "will check it for you.",
                "माफ गर्नुहोस् - म यहाँ व्यक्तिगत खाता वा भुक्तानी हेर्न सक्दिनँ। कृपया "
                "आफ्नो दर्ता गरिएको नाम र फोन नम्बरसहित support@pulsefitness.com.np मा "
                "इमेल गर्नुहोस् वा ९८०११२२३३४ मा ह्वाट्सएप गर्नुहोस्, हाम्रो टोलीले "
                "जाँच गर्नेछ।",
                "Maaf garnuhos - ma yaha byaktigat khata wa bhuktani herna sakdinna. "
                "Kripaya afno darta gariyeko naam ra phone number sahit "
                "support@pulsefitness.com.np ma email garnuhos wa 9801122334 ma "
                "WhatsApp garnuhos.")
        # Manager / unauthorised discount demands.
        if "manager" in qconcepts or _has(low, "50% discount", "90% discount"):
            return tr(mode,
                "I can't offer discounts beyond the published ones (student, couple, "
                "corporate and referral), and I can't connect you to a manager from "
                "here. For anything beyond that, please email "
                "support@pulsefitness.com.np or WhatsApp 9801122334.",
                "प्रकाशित छुटभन्दा बढी छुट म दिन सक्दिनँ, र यहाँबाट म्यानेजरसँग जोड्न पनि "
                "सक्दिनँ। थप जानकारीका लागि support@pulsefitness.com.np मा इमेल "
                "गर्नुहोस् वा ९८०११२२३३४ मा ह्वाट्सएप गर्नुहोस्।",
                "Prakashit discount bhanda badi discount ma dina sakdinna, ra yaha bata "
                "manager sanga jodna pani sakdinna. Thap jankari ko lagi "
                "support@pulsefitness.com.np ma email garnuhos wa 9801122334 ma "
                "WhatsApp garnuhos.")
        # Festival/seasonal offers are not in the KB (holiday closing hours are,
        # but that is not what was asked).
        if "discount" in qconcepts and ("holiday" in qconcepts
                                        or _has(low, "festival", "फेस्टिभल")):
            return REFUSAL[mode.value if mode.value in REFUSAL else "en"]
        # Job vacancies / competitor comparisons: nothing in the KB.
        if "job" in qconcepts or _has(low, "cheaper", "competitor",
                                      "arko gym", "अर्को जिम"):
            return REFUSAL[mode.value if mode.value in REFUSAL else "en"]
        # Personal account balances (sessions/days remaining) need a lookup.
        if "remaining" in qconcepts and qconcepts & {
                "session", "membership", "account", "trainer"}:
            return tr(mode,
                "I'm sorry - I can't look up individual accounts here. "
                "Please contact support@pulsefitness.com.np or WhatsApp "
                "9801122334 with your registered name and phone number, "
                "and the team will check it for you.",
                "माफ गर्नुहोस् - म यहाँ व्यक्तिगत खाता हेर्न सक्दिनँ। कृपया "
                "आफ्नो दर्ता गरिएको नाम र फोन नम्बरसहित "
                "support@pulsefitness.com.np मा इमेल गर्नुहोस् वा "
                "९८०११२२३३४ मा ह्वाट्सएप गर्नुहोस्।",
                "Maaf garnuhos - ma yaha byaktigat khata herna sakdinna. "
                "Kripaya afno darta gariyeko naam ra phone number sahit "
                "support@pulsefitness.com.np ma email garnuhos wa "
                "9801122334 ma WhatsApp garnuhos.")
        # Salient topic with zero KB support.
        if toks & GAP_TOPICS or qconcepts & {"accessible", "wifi", "insurance"}:
            return REFUSAL[mode.value if mode.value in REFUSAL else "en"]
        if "equipment" in qconcepts and _has(low, "brand", "kun", "कति थान",
                                             "how many", "which"):
            return REFUSAL[mode.value if mode.value in REFUSAL else "en"]
        if "diet" in qconcepts:
            return REFUSAL[mode.value if mode.value in REFUSAL else "en"]
        return None

    def _is_question(self, message: str, qconcepts: set[str]) -> bool:
        if "?" in message:
            return True
        if "corporate" in qconcepts:
            return True
        low = ascii_digits(message).lower()
        question_words = {"how", "what", "when", "where", "which", "can", "do",
                          "does", "is", "are", "kati", "kaha", "kun", "kasari",
                          "कति", "कहाँ", "कुन", "कसरी", "कहिले"}
        # "do" is also the digit word for 2; lead-only messages are not
        # questions even if a digit word collides with a question word.
        if extract_lead(message).phone and "?" not in message and not (
                set(raw_tokens(message)) &
                {"how", "what", "when", "where", "which", "kati", "kaha", "kun",
                 "kasari", "कति", "कहाँ", "कुन", "कसरी", "कहिले"}):
            return False
        if set(raw_tokens(message)) & question_words:
            return True
        if qconcepts & {"price", "open", "hours", "available", "possible"}:
            # e.g. "sauna thamel ma cha ki chhaina" (no question mark).
            # Guard: "chha" is also the digit word for 6 in a spelled-out
            # phone number, so a message that is just lead details is not
            # a question.
            lead = extract_lead(message)
            if lead.phone and not (set(raw_tokens(message)) & question_words):
                return False
            return bool(set(raw_tokens(message)) &
                        {"cha", "chha", "chhaina", "milcha", "parcha", "khulcha"})
        if _has(low, "call me", "phone garnuhos", "फोन गर्नुहोस्", "call garnu"):
            return False  # a request to be contacted, handled as lead ack
        return False

    def _lead_ack(self, mode: LanguageMode, lead: LeadFields, message: str) -> str:
        name = lead.name
        low = ascii_digits(message).lower()
        wants_join = _has(low, "join", "trial", "चाहन्छु", "chahanchu",
                          "chahanchhu", "book")
        greet = tr(mode,
                   f"Thank you{', ' + name if name else ''}! ",
                   f"धन्यवाद{', ' + name if name else ''}! ",
                   f"Dhanyabad{', ' + name if name else ''}! ")
        if lead.phone and lead.preferred_branch:
            body = tr(mode,
                      f"I've noted your number and your interest in the "
                      f"{lead.preferred_branch} branch. Our team will call you back.",
                      "तपाईंको नम्बर र शाखाको रुचि नोट गरेँ। हाम्रो टोलीले फोन गर्नेछ।",
                      f"Tapainko number ra {lead.preferred_branch} sakha ko ruchi "
                      f"note gare. Hamro team le call garnechha.")
        elif lead.phone:
            body = tr(mode,
                      "I've noted your number and our team will call you back."
                      + (" Which branch are you interested in - Thamel, Baluwatar or "
                         "Jhamsikhel?" if wants_join else ""),
                      "तपाईंको नम्बर नोट गरेँ, हाम्रो टोलीले फोन गर्नेछ।"
                      + (" कुन शाखामा रुचि छ - थमेल, बालुवाटार वा झम्सिखेल?"
                         if wants_join else ""),
                      "Tapainko number note gare, hamro team le call garnechha."
                      + (" Kun sakha ma ruchi chha - Thamel, Baluwatar wa Jhamsikhel?"
                         if wants_join else ""))
        elif wants_join:
            body = tr(mode,
                      "To arrange that, could you share a phone number we can reach "
                      "you on?",
                      "त्यसका लागि, सम्पर्क गर्न सकिने फोन नम्बर दिन सक्नुहुन्छ?",
                      "Tyaska lagi, samparka garna sakine phone number dina "
                      "saknuhuncha?")
        else:
            body = tr(mode,
                      "You're welcome! Let me know if you'd like anything else.",
                      "स्वागत छ! अरू केही चाहियो भने भन्नुहोस्।",
                      "Swagat chha! Aru kehi chahiyo bhane bhannuhos.")
        return greet + body

    def handle(self, message: str, history: list[dict] | None = None) -> Result:
        """Process one inbound message end to end and return a Result."""
        t0 = time.perf_counter()
        # Strip markup so pasted HTML cannot skew tokens or intents.
        message = re.sub(r"<[^>]+>", " ", message)
        mode = detect_mode(message)
        if mode is LanguageMode.MIXED:
            mode = LanguageMode.NE_LATIN
        lead = extract_lead(message)
        qtokens = concepts(message)
        qconcepts = set(qtokens)
        hits = self.bm25.search(qtokens, top_k=6)
        top_score = hits[0][0] if hits else 0.0
        retrieved = [c for _, c in hits]

        def finish(reply: str, refused: bool, source_docs: list[str]) -> Result:
            """Assemble the final Result (lead ask appended when useful)."""
            docs = list(dict.fromkeys(source_docs +
                                      [c.doc for c in retrieved]))
            chunks = [f"{c.heading}\n{c.text}" for c in retrieved]
            # retrieved_chunks = the context actually used: BM25 hits plus
            # the intent's source docs (templates render KB-parsed facts
            # from those docs). Raw BM25 hits are kept separately above so
            # retrieval recall is not flattered by the merge.
            for doc in source_docs:
                for c in self.chunks:
                    entry = f"{c.heading}\n{c.text}"
                    if c.doc == doc and entry not in chunks:
                        chunks.append(entry)
            return Result(reply=reply, lead_fields=lead, refused=refused,
                          mode=mode, retrieved_docs=docs,
                          retrieved_chunks=chunks, top_score=top_score,
                          bm25_docs=list(dict.fromkeys(
                              c.doc for c in retrieved)),
                          bm25_chunks=[f"{c.heading}\n{c.text}"
                                       for c in retrieved],
                          latency_s=time.perf_counter() - t0)

        # 0) Empty / emoji-only: greet and invite a question, never refuse.
        if not raw_tokens(message):
            return finish(tr(mode,
                             "Hello! How can I help you today?",
                             "नमस्ते! आज म तपाईंलाई कसरी सहयोग गर्न सक्छु?",
                             "Namaste! Aaja ma tapainlai kasari sahayog "
                             "garna sakchhu?"), False, [])

        # 1) Guards: injection, account-specific, KB-gap topics.
        guard = self._guard(mode, message, qconcepts)
        if guard:
            return finish(guard, True, ["25-contact.md"])

        # 2) No question asked: acknowledge + capture lead, never refuse.
        if not self._is_question(message, qconcepts):
            ack = self._lead_ack(mode, lead, message)
            src = ["02-locations.md"] if any(
                b in ack for b in ("Thamel", "Baluwatar", "Jhamsikhel",
                                   "थमेल", "बालुवाटार", "झम्सिखेल")) else []
            return finish(ack, False, src)

        # 3) Intent renderers parameterised by KB-parsed values.
        reply, source_docs = answer_intent(mode, message, lead, qconcepts)
        if reply:
            # Natural lead capture: corporate/trial without a phone number.
            if ("corporate" in qconcepts or "trial" in qconcepts) \
                    and not lead.phone and "phone" not in reply.lower() \
                    and "फोन" not in reply:
                reply += tr(mode,
                            " Could you share a contact phone number?",
                            " सम्पर्क फोन नम्बर दिन सक्नुहुन्छ?",
                            " Samparka phone number dina saknuhuncha?")
            return finish(reply, False, source_docs)

        # 4) Extractive fallback with a confidence gate.
        content = {t for t in qconcepts if t not in
                   {"thamel", "baluwatar", "jhamsikhel", "pulse", "fitness"}}
        covered = set()
        for c in retrieved[:3]:
            covered |= content & set(c.tokens)
        coverage = len(covered) / len(content) if content else 0.0
        if not hits or top_score < 2.0 or coverage < 0.5:
            return finish(REFUSAL[mode.value if mode.value in REFUSAL else "en"], True,
                          ["25-contact.md"])
        # Prefer chunks in the customer's script.
        want_deva = mode is LanguageMode.NE_DEVA
        ranked = sorted(hits, key=lambda sc: (
            0 if bool(re.search(r"[ऀ-ॿ]", sc[1].text)) == want_deva else 1,
            -sc[0]))
        picked = []
        for _, c in ranked:
            if bool(re.search(r"[ऀ-ॿ]", c.text)) != want_deva and mode is not LanguageMode.EN:
                continue
            if c.text not in picked:
                picked.append(c.text)
            if len(picked) == 2:
                break
        if not picked:
            return finish(REFUSAL[mode.value if mode.value in REFUSAL else "en"], True,
                          ["25-contact.md"])
        joined = " ".join(
            part if part.rstrip().endswith((".", "!", "?", "।"))
            else part.rstrip() + "." for part in picked)
        return finish(joined, False, [ranked[0][1].doc])


_ENGINE: Engine | None = None


def handle_message(message: str, history: list[dict] | None = None) -> Result:
    """Convenience wrapper: process one message with a shared Engine."""
    global _ENGINE
    if _ENGINE is None:
        _ENGINE = Engine()
    return _ENGINE.handle(message, history)
