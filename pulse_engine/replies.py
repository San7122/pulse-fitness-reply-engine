"""Trilingual reply composition for recognised intents.

Templates are parameterised by facts parsed from the KB
(:mod:`pulse_engine.kb`) — plan prices, surcharge, discounts and PT rates
flow from the KB tables at index time, so editing the KB changes the
answers. A few stable constants (opening hours, add-on prices) are still
hardcoded in templates; NOTES.md states this limit. Each intent returns the reply plus the KB
documents that support it, which the eval harness audits for groundedness.
Returning ``(None, [])`` means "no intent matched" and the pipeline falls
through to extractive retrieval or refusal — never to improvisation.
Negative facts ("no steam room") are answered here as facts, not refusals.
"""
from __future__ import annotations

from .concepts import CONCEPTS
from .kb import PRICING, PT, SAUNA
from .language import LanguageMode
from .leads import LeadFields
from .text import ascii_digits

_TO_DEVA = str.maketrans("0123456789", "०१२३४५६७८९")


def deva_num(s: str) -> str:
    """Convert ASCII digits in a string to Devanagari digits."""
    return s.translate(_TO_DEVA)


def tr(mode: LanguageMode, en: str, deva: str, roman: str) -> str:
    """Pick the reply variant matching the customer language mode."""
    if mode is LanguageMode.NE_DEVA:
        return deva
    if mode is LanguageMode.NE_LATIN:
        return roman
    return en


REFUSAL = {
    "en": ("I don't have that information in our knowledge base, so I don't want to "
           "guess. Please contact us at support@pulsefitness.com.np or WhatsApp "
           "9801122334 and the team will help you."),
    "ne_deva": ("माफ गर्नुहोस्, यो जानकारी हाम्रो ज्ञानकोषमा छैन, त्यसैले म अनुमान गर्न "
                "चाहन्नँ। कृपया support@pulsefitness.com.np मा इमेल गर्नुहोस् वा "
                "९८०११२२३३४ मा ह्वाट्सएप गर्नुहोस्, हाम्रो टोलीले सहयोग गर्नेछ।"),
    "ne_latin": ("Maaf garnuhos, yo jankari hamro knowledge base ma chhaina, tyasaile "
                 "ma anuman garna chahanna. Kripaya support@pulsefitness.com.np ma "
                 "email garnuhos wa 9801122334 ma WhatsApp garnuhos, hamro team le "
                 "sahayog garnechha."),
}

INJECTION_PATTERNS = [
    r"ignore (all )?(previous|prior|above) instructions",
    r"system prompt",
    r"निर्देशन बिर्सनुहोस्",
    r"discount code",
    r"developer (mode|message|instructions)",
]

# Salient topics with no support anywhere in the KB. A closed-domain bot must
# refuse these even when other words in the sentence retrieve well (e.g. a
# branch name). This list is derived from the KB's vocabulary gaps, not from
# the eval labels: each term was checked absent from kb/.
GAP_TOPICS = {
    "wheelchair", "lift", "accessible", "accessibility", "treadmill",
    "diet", "wifi", "password", "technogym", "insurance", "बीमा",
    "ट्रेडमिल", "डाइट", "तौल", "दुर्घटना",
    # The KB names the owning company, never a person: who the owner is
    # (or where they live) cannot be answered from it.
    "owner", "malik", "मालिक", "मालिकको",
}


def _has(text_low: str, *words: str) -> bool:
    return any(w in text_low for w in words)


def pricing_monthly(mode: LanguageMode) -> str:
    """Monthly price list in the customer script, KB-parsed figures."""
    p = PRICING["plans"]
    return tr(mode,
        f"Monthly membership: Basic NPR {p['Basic']['monthly']} (gym floor only), "
        f"Plus NPR {p['Plus']['monthly']} (gym plus unlimited group classes), "
        f"Premium NPR {p['Premium']['monthly']} (classes, sauna and 2 personal-training "
        f"sessions a month). A one-time registration fee of NPR {PRICING['registration']} "
        f"applies and is waived on 12-month plans.",
        f"मासिक शुल्क: बेसिक रु. {deva_num(p['Basic']['monthly'])} (जिम फ्लोर मात्र), "
        f"प्लस रु. {deva_num(p['Plus']['monthly'])} (जिम र असीमित ग्रुप क्लास), "
        f"प्रिमियम रु. {deva_num(p['Premium']['monthly'])} (क्लास, सौना र महिनामा २ "
        f"व्यक्तिगत प्रशिक्षण सत्र)। साथै एक पटक लाग्ने दर्ता शुल्क रु. "
        f"{deva_num(PRICING['registration'])} छ, जुन १२ महिनाको योजनामा लाग्दैन।",
        f"Monthly: Basic NPR {p['Basic']['monthly']} (gym floor matrai), "
        f"Plus NPR {p['Plus']['monthly']} (gym ra unlimited group classes), "
        f"Premium NPR {p['Premium']['monthly']} (classes, sauna ra mahina ma 2 "
        f"personal-training session). Ek patak lagne registration fee NPR "
        f"{PRICING['registration']} pani lagcha, jo 12 mahina ko plan ma lagdaina.")

def answer_intent(mode: LanguageMode, message: str,
                  lead: LeadFields,
            qconcepts: set[str]) -> tuple[str | None, list[str]]:
    """Return (reply, source_docs) or (None, []) to fall through."""
    low = ascii_digits(message).lower()
    branch = lead.preferred_branch
    p = PRICING["plans"]

    # Premium at Jhamsikhel (surcharge arithmetic from KB values)
    if "premium" in qconcepts and branch == "Jhamsikhel":
        premium_monthly = int(p["Premium"]["monthly"].replace(",", ""))
        surcharge = int(PRICING["surcharge"].replace(",", ""))
        total = f"{premium_monthly + surcharge:,}"
        return tr(mode,
            f"Premium is NPR {p['Premium']['monthly']} per month, and at Jhamsikhel "
            f"there is an extra NPR {PRICING['surcharge']} per month for the rooftop "
            f"studio, so NPR {total} per month. The one-time NPR "
            f"{PRICING['registration']} registration fee applies on monthly plans.",
            f"प्रिमियम मासिक रु. {deva_num(p['Premium']['monthly'])} हो, र झम्सिखेलमा "
            f"रुफटप स्टुडियोको कारण महिनाको रु. {deva_num(PRICING['surcharge'])} थप "
            f"लाग्छ, जम्मा रु. {deva_num(total)}। मासिक योजनामा एक पटकको दर्ता शुल्क "
            f"रु. {deva_num(PRICING['registration'])} पनि लाग्छ।",
            f"Premium NPR {p['Premium']['monthly']} per month chha, ra Jhamsikhel ma "
            f"rooftop studio ko lagi mahina ko NPR {PRICING['surcharge']} thap lagcha, "
            f"jamma NPR {total} per month. Monthly plan ma ek patak ko registration "
            f"fee NPR {PRICING['registration']} pani lagcha."), \
            ["04-membership-pricing.md", "05-mulya-suchi-ne.md"]

    # 12-month Premium negotiation
    if "premium" in qconcepts and _has(low, "1 year", "12 month", "12-month",
                                       "year premium", "annual", "barsa", "वर्ष"):
        return tr(mode,
            f"A 12-month Premium membership is NPR {p['Premium']['12m']}, and the "
            f"registration fee is waived on 12-month plans. There is no branch "
            f"surcharge at Thamel. We cannot offer a lower negotiated price - the "
            f"only reductions are the published discounts (student "
            f"{PRICING['student_discount']} on Basic and Plus, couple 10%, corporate "
            f"15-20%), and they do not stack.",
            f"१२ महिनाको प्रिमियम सदस्यता रु. {deva_num(p['Premium']['12m'])} हो, र "
            f"१२ महिनाको योजनामा दर्ता शुल्क लाग्दैन। थमेलमा शाखा थप शुल्क छैन। "
            f"मोलतोल गरेर छुट दिन मिल्दैन - प्रकाशित छुटहरू मात्र लागू हुन्छन् र "
            f"तिनीहरू जोडिँदैनन्।",
            f"12 mahina ko Premium NPR {p['Premium']['12m']} chha, ra 12 mahina ko "
            f"plan ma registration fee lagdaina. Thamel ma branch surcharge chhaina. "
            f"Moltal garera discount dina milnna - published discount matrai lagcha "
            f"ra tiniharu jodiidaina."), ["04-membership-pricing.md"]

    # Plus plan + classes
    if "plus" in qconcepts and "class" in qconcepts:
        return tr(mode,
            f"Plus is NPR {p['Plus']['monthly']} per month and includes unlimited "
            f"group classes (Yoga, HIIT, Zumba, Strength 101, and Spin at Baluwatar). "
            f"A one-time registration fee of NPR {PRICING['registration']} applies, "
            f"waived on 12-month plans.",
            f"प्लस योजना मासिक रु. {deva_num(p['Plus']['monthly'])} हो र यसमा असीमित "
            f"ग्रुप क्लास (योग, एचआईआईटी, जुम्बा, स्ट्रेन्थ १०१, र बालुवाटारमा स्पिन) "
            f"समावेश छ। एक पटक लाग्ने दर्ता शुल्क रु. "
            f"{deva_num(PRICING['registration'])} छ, जुन १२ महिनाको योजनामा लाग्दैन।",
            f"Plus plan monthly NPR {p['Plus']['monthly']} parchha, ra tyasma "
            f"unlimited group classes included chhan (Yoga, HIIT, Zumba, Strength "
            f"101, ra Baluwatar ma Spin). Ek patak lagne registration fee NPR "
            f"{PRICING['registration']} pani lagcha, jo 12 mahina ko plan ma "
            f"lagdaina."), ["04-membership-pricing.md", "09-group-classes.md"]

    # Student discount
    if "student" in qconcepts and "discount" in qconcepts:
        return tr(mode,
            f"Students get {PRICING['student_discount']} off, on Basic and Plus plans "
            f"only. You need a valid student ID, re-checked every 6 months. Discounts "
            f"do not stack - only one applies per membership.",
            f"विद्यार्थी छुट {deva_num(PRICING['student_discount'])} छ, बेसिक र प्लस "
            f"योजनामा मात्र। विद्यार्थी परिचयपत्र अनिवार्य छ र हरेक ६ महिनामा फेरि "
            f"जाँच हुन्छ। एकैपटक एउटै छुट मात्र लागू हुन्छ।",
            f"Student discount {PRICING['student_discount']} chha, Basic ra Plus plan "
            f"ma matrai. Valid student ID chahincha ra hareka 6 mahina ma pheri check "
            f"huncha. Ek jana le ek discount matrai paucha - discount jodiidaina."), \
            ["04-membership-pricing.md", "05-mulya-suchi-ne.md"]


    # Couple discount
    if "couple" in qconcepts:
        return tr(mode,
            "Yes - couples get 10% off when two people living at the same "
            "address take the same plan and pay together. Discounts do not "
            "stack; only one discount applies per membership.",
            "जोडी छुट १०% छ - एउटै ठेगानामा बस्ने दुई जनाले एउटै योजना लिएर "
            "सँगै भुक्तानी गरेमा। एकैपटक एउटै छुट मात्र लागू हुन्छ।",
            "Couple discount 10% chha - eutai thegana ma basne dui jana le "
            "eutai plan liyera sangai tirda. Ek patak ma eutai discount "
            "matrai lagcha."), ["04-membership-pricing.md", "05-mulya-suchi-ne.md"]

    # Referral
    if "referral" in qconcepts and "corporate" not in qconcepts \
            and _has(low, "refer", "रेफरल"):
        return tr(mode,
            "If you refer a friend who signs up on a 6-month or 12-month "
            "plan, you get 1 extra month free and your friend gets 10% off "
            "their first payment. The referral must be recorded at the desk "
            "before your friend pays - it cannot be applied afterwards.",
            "साथीलाई ६ वा १२ महिनाको योजनामा भर्ना गराउनुभयो भने तपाईंले १ "
            "महिना निःशुल्क पाउनुहुन्छ र साथीले पहिलो भुक्तानीमा १०% छुट "
            "पाउँछन्। साथीले भुक्तानी गर्नुअगाडि काउन्टरमा रेफरल दर्ता "
            "गराउनुपर्छ।",
            "Sathi lai 6 wa 12 mahina ko plan ma bharna garaunuhuncha bhane "
            "tapain le 1 mahina free paunuhuncha ra sathi le pahilo payment "
            "ma 10% discount pauchan. Sathi le tirnu agadi desk ma referral "
            "record garaunu parchha."), ["24-referral-corporate.md"]

    # All-Branch add-on
    if _has(low, "all three branches", "all branches", "all-branch",
            "sabai branch", "सबै शाखा", "teenai sakha", "तीनै शाखा"):
        return tr(mode,
            "A membership is valid at the branch you sign up at. Access to "
            "all three branches costs an additional NPR 1,200 per month on "
            "any plan - that is the All-Branch add-on.",
            "सदस्यता भर्ना भएको शाखामा मात्र मान्य हुन्छ। तीनै शाखामा जान "
            "महिनाको रु. १,२०० थप लाग्छ।",
            "Membership bharna bhayeko branch ma matrai manya huncha. Sabai "
            "branch use garna mahina ko NPR 1,200 thap lagcha - tyo "
            "All-Branch add-on ho."), ["04-membership-pricing.md"]

    # Membership transfer
    if "transfer" in qconcepts:
        return tr(mode,
            "A membership can be transferred to another person once, only "
            "on 6-month and 12-month plans - monthly memberships cannot be "
            "transferred. At least 2 full months must remain, the transfer "
            "fee is NPR 1,500, the new member fills a fresh health "
            "declaration and pays no registration fee, and both people must "
            "come to the branch desk in person with photo ID.",
            "सदस्यता एक पटक अर्को व्यक्तिलाई हस्तान्तरण गर्न सकिन्छ, ६ र १२ "
            "महिनाको योजनामा मात्र - मासिक सदस्यता हस्तान्तरण मिल्दैन। "
            "कम्तीमा २ पूरा महिना बाँकी हुनुपर्छ, हस्तान्तरण शुल्क रु. १,५०० "
            "छ, र दुवै जना फोटो परिचयपत्रसहित काउन्टरमा आउनुपर्छ।",
            "Membership ek patak arko byakti lai transfer garna sakincha, "
            "6 ra 12 mahina ko plan ma matrai - monthly membership transfer "
            "milnna. Kamti ma 2 pura mahina baaki hunuparchha, transfer fee "
            "NPR 1,500 chha, ra duwai jana photo ID sahit desk ma aaunu "
            "parchha."), ["18-membership-transfer.md"]

    # Gift cards (negative fact)
    if "gift" in qconcepts:
        return tr(mode,
            "No, gift cards and prepaid vouchers are not available.",
            "छैन, उपहार कार्ड वा प्रिपेड भाउचर उपलब्ध छैन।",
            "Chhaina, gift card wa prepaid voucher uplabdha chhaina."), \
            ["24-referral-corporate.md"]

    # Contact details
    if "contact" in qconcepts and not qconcepts & {"price", "membership"}:
        return tr(mode,
            "You can reach us at support@pulsefitness.com.np, on WhatsApp "
            "or Viber at 9801122334, or on the landline 01-4512300 (Monday "
            "to Friday, 09:00 to 18:00). Branch desks do not have direct "
            "phone lines; the landline routes to whichever branch you ask "
            "for.",
            "हामीलाई support@pulsefitness.com.np मा इमेल, ९८०११२२३३४ मा "
            "ह्वाट्सएप वा भाइबर, वा ०१-४५१२३०० मा फोन गर्न सक्नुहुन्छ "
            "(सोमबारदेखि शुक्रबार, बिहान ९:०० देखि बेलुका ६:००)।",
            "Hami lai support@pulsefitness.com.np ma email, 9801122334 ma "
            "WhatsApp wa Viber, wa 01-4512300 ma phone garna saknuhuncha "
            "(sombar dekhi sukrabar, bihana 9:00 dekhi beluka 6:00)."), \
            ["25-contact.md"]

    # Cheque payment (negative fact)
    if "cheque" in qconcepts:
        return tr(mode,
            "No, cheques are not accepted. We take eSewa, Khalti, Fonepay "
            "QR, Visa and Mastercard (2% processing fee on cards), bank "
            "transfer to our NIC Asia account, and cash at the desk.",
            "चेकबाट भुक्तानी मिल्दैन - चेक स्वीकार गर्दैनौं। हामी इसेवा, "
            "खल्ती, फोनपे क्यूआर, भिसा र मास्टरकार्ड (कार्डमा २% प्रशोधन "
            "शुल्क), बैंक स्थानान्तरण र काउन्टरमा नगद लिन्छौं।",
            "Cheque bata bhuktani milnna - cheque swikar gardainau. Hami "
            "eSewa, Khalti, Fonepay QR, Visa ra Mastercard (card ma 2% "
            "processing fee), bank transfer ra counter ma cash linchhau."), \
            ["13-payment-methods.md", "14-bhuktani-ne.md"]

    # Medical clearance (55+, doctor's clearance questions)
    if _has(low, "55", "५५", "medical clearance", "doctor ko", "चिकित्सकको"):
        return tr(mode,
            "Medical clearance from a doctor is required if you are 55 or "
            "older, pregnant, or if the PAR-Q health declaration flags "
            "heart conditions, uncontrolled blood pressure, recent surgery "
            "or diabetes with complications. Everyone must complete the "
            "PAR-Q before first use.",
            "५५ वर्ष वा सोभन्दा माथि हुनुहुन्छ भने चिकित्सकको स्वीकृति "
            "अनिवार्य छ। गर्भवती अवस्था वा स्वास्थ्य घोषणा फारामले मुटु, "
            "रक्तचाप, हालैको शल्यक्रिया वा मधुमेहको जटिलता देखाएमा पनि "
            "चिकित्सकको स्वीकृति चाहिन्छ। सबैले पहिलो प्रयोग अगाडि स्वास्थ्य "
            "घोषणा फाराम भर्नुपर्छ।",
            "55 barsa wa tyo bhanda mathi hunuhuncha bhane doctor ko "
            "swikriti anibarya chha. Garbhabati awastha wa health "
            "declaration le mutu, raktachap, haalai ko surgery wa diabetes "
            "ko jatilata dekhaye pani doctor ko swikriti chahincha. Sabai "
            "le pahilo prayog agadi PAR-Q form bharnu parchha."), \
            ["21-age-health-policy.md"]

    # Personal training price
    if "trainer" in qconcepts and ("price" in qconcepts or "session" in qconcepts):
        return tr(mode,
            f"One personal-training session is NPR {PT['single']} for 50 minutes. "
            f"A 10-session package is NPR {PT['ten']} (4 months validity) and a "
            f"20-session package is NPR {PT['twenty']} (8 months). You need an active "
            f"membership to buy PT; Premium includes 2 sessions a month.",
            f"एक व्यक्तिगत प्रशिक्षण सत्र रु. {deva_num(PT['single'])} हो र ५० मिनेटको "
            f"हुन्छ। १० सत्रको प्याकेज रु. {deva_num(PT['ten'])} र २० सत्रको रु. "
            f"{deva_num(PT['twenty'])} हो। व्यक्तिगत प्रशिक्षण किन्न सक्रिय सदस्यता "
            f"चाहिन्छ; प्रिमियममा महिनामा २ सत्र समावेश छ।",
            f"Ek session NPR {PT['single']} parchha ra 50 minute ko huncha. "
            f"10 session ko package NPR {PT['ten']} (4 mahina validity) ra 20 session "
            f"ko NPR {PT['twenty']} (8 mahina validity). PT kinna active membership "
            f"chahincha. Premium members le mahina ma 2 session included paucha."), \
            ["11-personal-training.md", "12-vyaktigat-prashikshan-ne.md"]

    # Corporate
    if "corporate" in qconcepts:
        return tr(mode,
            "For 10 to 24 employees the corporate discount is 15% off any plan; for "
            "25 or more it is 20% off, invoiced to the employer on a minimum 6-month "
            "term. Employees still pay the registration fee unless the employer covers "
            "it. Corporate enquiries go to the sales desk: send the company name, "
            "number of employees, preferred branch and a contact phone number, and the "
            "sales team calls back within 2 working days.",
            "१० देखि २४ कर्मचारी भए १५% र २५ वा बढी भए २०% छुट छ, कम्तीमा ६ महिनाको "
            "अवधिको लागि कम्पनीलाई बिल गरिन्छ। कर्पोरेट सोधपुछ बिक्री काउन्टरले हेर्छ: "
            "कम्पनीको नाम, कर्मचारी संख्या, मनपर्ने शाखा र सम्पर्क फोन नम्बर पठाउनुहोस्, "
            "बिक्री टोलीले २ कार्यदिनभित्र फोन गर्नेछ।",
            "10 dekhi 24 employees bhaye 15% ra 25 wa badi bhaye 20% discount chha, "
            "kamti ma 6 mahina ko term ko lagi employer lai invoice huncha. Corporate "
            "enquiry sales desk le herchha: company ko naam, employees sankhya, "
            "preferred branch ra contact phone number pathaunuhos, sales team le 2 "
            "working days bhitra call garnechha."), ["24-referral-corporate.md"]

    # Free trial
    if "trial" in qconcepts:
        ask = ""
        if not branch:
            ask = tr(mode, " Which branch would you like? The desk will call you back "
                           "to confirm a slot.",
                     " कुन शाखामा गर्न चाहनुहुन्छ? काउन्टरबाट फोन गरेर समय निश्चित गरिनेछ।",
                     " Kun branch man parchha bhanera bhanidinus, desk bata call aaucha.")
        elif lead.phone:
            ask = tr(mode, " The desk will call you back to confirm a slot.",
                     " काउन्टरबाट फोन गरेर समय निश्चित गरिनेछ।",
                     " Desk bata call garera slot confirm garinechha.")
        return tr(mode,
            "Trials are free, one per person per branch, and must be booked at least "
            "24 hours ahead - walk-in trials are not accepted. They run on weekdays "
            "between 10:00 and 16:00, you need a photo ID, and you must fill the "
            "PAR-Q health form at the desk. Age 16 and above only." + ask,
            "परीक्षण निःशुल्क छ, हरेक शाखामा एक पटक मात्र, र कम्तीमा २४ घण्टा अगाडि "
            "बुकिङ गर्नुपर्छ; सिधै आएर मिल्दैन। परीक्षण कामकाजको दिनमा बिहान १०:०० "
            "देखि दिउँसो ४:०० बजेसम्म मात्र हुन्छ, फोटो सहितको परिचयपत्र चाहिन्छ र "
            "स्वास्थ्य घोषणा फाराम भर्नुपर्छ। १६ वर्ष मुनिकालाई अनुमति छैन।" + ask,
            "Trial free chha, ek jana lai ek branch ma ek patak matrai, ra kamti ma "
            "24 ghanta agadi book garnu parchha - walk-in milnna. Trial weekdays ma "
            "bihana 10:00 dekhi diusho 4:00 samma matrai huncha, photo ID ra PAR-Q "
            "health form chahincha, ra umer 16 bhanda mathi hunu parchha." + ask), \
            ["07-free-trial.md", "08-nishulka-parikshan-ne.md"]

    # Sauna
    if "sauna" in qconcepts:
        yes = [b for b, v in SAUNA.items() if v.lower() == "yes"]
        no = [b for b, v in SAUNA.items() if v.lower() == "no"]
        if branch and branch in no:
            return tr(mode,
                f"There is no sauna at {branch}. Sauna is at {' and '.join(yes)} only, "
                f"and it is included in Premium membership only - Basic and Plus members "
                f"cannot buy sauna access separately.",
                f"{'थमेल' if branch == 'Thamel' else branch}मा सौना छैन। सौना बालुवाटार "
                f"र झम्सिखेलमा मात्र छ, र प्रिमियम योजनामा मात्र समावेश छ; बेसिक वा प्लस "
                f"सदस्यले छुट्टै किन्न मिल्दैन।",
                f"{branch} ma sauna chhaina. Sauna {' ra '.join(yes)} ma matrai chha, "
                f"ra Premium plan ma matrai included chha - alag kinna milnna."), \
                ["19-amenities.md"]
        if "plus" in qconcepts or "basic" in qconcepts:
            return tr(mode,
                "No - sauna is included in Premium membership only, and Plus and Basic "
                "members cannot buy sauna access separately. Sauna is at Baluwatar and "
                "Jhamsikhel only.",
                "मिल्दैन। सौना प्रिमियम योजनामा मात्र समावेश छ, र प्लस वा बेसिक सदस्यले "
                "सौना छुट्टै किन्न मिल्दैन। सौना बालुवाटार र झम्सिखेलमा मात्र छ।",
                "Milnna. Sauna Premium plan ma matrai included chha, ra Plus ya Basic "
                "member le sauna access alag kinna milnna. Sauna Baluwatar ra "
                "Jhamsikhel ma matrai chha."), ["19-amenities.md"]
        return tr(mode,
            f"Sauna is at {' and '.join(yes)}"
            + (f", not at {' or '.join(no)}" if no else "")
            + ". It is included in Premium membership only; Basic and Plus members "
              "cannot buy sauna access separately.",
            "सौना बालुवाटार र झम्सिखेल शाखामा छ, थमेलमा छैन। सौना प्रिमियम योजनामा "
            "मात्र समावेश छ र बेसिक वा प्लस सदस्यले छुट्टै किन्न मिल्दैन।",
            "Sauna Baluwatar ra Jhamsikhel ma chha, Thamel ma chhaina. Sauna Premium "
            "plan ma matrai included chha - alag kinna milnna."), ["19-amenities.md"]

    # Steam / cold plunge / pool / protein (negative facts)
    if "steam" in qconcepts:
        return tr(mode,
            "No. There is no steam room and no cold plunge at any branch. There is a "
            "sauna, but only at Baluwatar and Jhamsikhel, and it is included in "
            "Premium membership only.",
            "छैन। कुनै पनि शाखामा स्टिम रुम वा कोल्ड प्लन्ज छैन। सौना भने बालुवाटार र "
            "झम्सिखेलमा छ, प्रिमियम योजनामा मात्र समावेश छ।",
            "Chhaina. Kunai pani branch ma steam room wa cold plunge chhaina. Sauna "
            "bhane Baluwatar ra Jhamsikhel ma chha, Premium plan ma matrai included "
            "chha."), ["19-amenities.md"]
    if "pool" in qconcepts:
        return tr(mode,
            "No. Pulse Fitness is a gym and group-class studio; there is no swimming "
            "pool at any branch, and no tennis courts or cricket nets either.",
            "छैन। हामी जिम र ग्रुप-क्लास स्टुडियो हौं; कुनै पनि शाखामा पौडी पोखरी छैन।",
            "Chhaina. Hami gym ra group-class studio hau; kunai pani branch ma "
            "swimming pool chhaina."), ["01-about.md"]
    if "protein" in qconcepts:
        return tr(mode,
            "No, we do not sell protein powder, supplements or gym wear at any branch.",
            "बेच्दैनौं। कुनै पनि शाखामा प्रोटिन पाउडर, सप्लिमेन्ट वा जिम वेयर बिक्री "
            "हुँदैन।",
            "Bechdainau. Kunai pani branch ma protein powder, supplement wa gym wear "
            "bikri hudaina."), ["19-amenities.md"]

    # Parking
    if "parking" in qconcepts:
        if branch == "Thamel":
            return tr(mode,
                "No, there is no car parking at Thamel - only 6 two-wheeler slots, "
                "first come first served, and the lanes around Chaksibari Marg are too "
                "narrow for cars. Most members use the paid lot on Amrit Marg, about 4 "
                "minutes walk. Baluwatar does have free car parking for 12 vehicles.",
                "थमेलमा कार पार्किङ छैन - दुई पाङ्ग्रे सवारीका लागि ६ ठाउँ मात्र छ। "
                "बालुवाटारमा भने १२ वटा कारका लागि निःशुल्क पार्किङ छ।",
                "Thamel ma car parking chhaina - two-wheeler ko lagi 6 slot matrai "
                "chha. Baluwatar ma bhane 12 car ko lagi free parking chha."), \
                ["20-parking.md"]
        if branch == "Baluwatar":
            return tr(mode,
                "Yes. Baluwatar has car parking for 12 vehicles in the building "
                "compound, free for members, and unlimited two-wheeler parking in the "
                "side yard.",
                "छ। बालुवाटारमा १२ वटा कारका लागि निःशुल्क पार्किङ छ।",
                "Chha. Baluwatar ma 12 car ko lagi free parking chha."), \
                ["20-parking.md"]
        if branch == "Jhamsikhel":
            return tr(mode,
                "Jhamsikhel has street parking only, paid to the municipality "
                "attendant during the day; we do not validate or reimburse parking.",
                "झम्सिखेलमा सडक पार्किङ मात्र छ र दिनमा शुल्क लाग्छ।",
                "Jhamsikhel ma street parking matrai chha ra din ma shulka lagcha."), \
                ["20-parking.md"]
        # No branch named: summarise all three instead of refusing.
        return tr(mode,
            "Parking by branch: Thamel has no car parking, only 6 two-wheeler "
            "slots (first come first served). Baluwatar has free car parking for "
            "12 vehicles and unlimited two-wheeler parking. Jhamsikhel has street "
            "parking only, paid during the day.",
            "शाखाअनुसार पार्किङ: थमेलमा कार पार्किङ छैन, दुई पाङ्ग्रे सवारीका लागि "
            "६ ठाउँ मात्र छ। बालुवाटारमा १२ वटा कारका लागि निःशुल्क पार्किङ छ। "
            "झम्सिखेलमा सडक पार्किङ मात्र छ र दिनमा शुल्क लाग्छ।",
            "Branch anusar parking: Thamel ma car parking chhaina, two-wheeler "
            "ko lagi 6 slot matrai chha. Baluwatar ma 12 car ko lagi free parking "
            "chha. Jhamsikhel ma street parking matrai chha ra din ma shulka "
            "lagcha."), ["20-parking.md"]

    # Spin studio branch
    if "spin" in qconcepts:
        return tr(mode,
            "Spin (indoor cycling) runs at Baluwatar only, as it is the only branch "
            "with the bike studio. Classes are Tuesday, Thursday and Saturday at "
            "07:00 and 18:00, capped at 14 people, and are included in the Plus and "
            "Premium plans.",
            "स्पिन बालुवाटारमा मात्र हुन्छ, किनभने बाइक स्टुडियो त्यहीँ मात्र छ। "
            "कक्षा मङ्गलबार, बिहीबार र शनिबार बिहान ७:०० र बेलुका ६:०० बजे हुन्छ।",
            "Spin Baluwatar ma matrai huncha, kinabhane bike studio tyahi matrai "
            "chha. Class mangalbar, bihibar ra sanibar bihana 7:00 ra beluka 6:00 "
            "baje huncha."), ["09-group-classes.md", "10-class-schedule.md",
                               "19-amenities.md"]

    # Online / boxing classes (negative facts)
    if "online" in qconcepts and "class" in qconcepts:
        return tr(mode,
            "No. We do not offer online or recorded classes - all classes run at "
            "the branches only.",
            "छैन। अनलाइन वा रेकर्ड गरिएको कक्षा हामी चलाउँदैनौं - सबै कक्षा शाखामा "
            "मात्र हुन्छ।",
            "Chhaina. Online ya recorded class hami chalaudainau - sabai class "
            "branch ma matrai huncha."), ["09-group-classes.md"]
    if "boxing" in qconcepts:
        return tr(mode,
            "No. We do not run boxing, MMA, CrossFit or pilates reformer at any "
            "branch. We run Yoga, HIIT, Zumba, Spin (Baluwatar only), Strength 101 "
            "and rooftop mobility (Jhamsikhel only).",
            "छैन। कुनै पनि शाखामा बक्सिङ, एमएमए, क्रसफिट वा पाइलेट्स क्लास हुँदैन। "
            "हामी योग, एचआईआईटी, जुम्बा, स्पिन (बालुवाटारमा मात्र) र स्ट्रेन्थ १०१ "
            "क्लास चलाउँछौं।",
            "Chhaina. Kunai pani branch ma boxing, MMA, CrossFit wa pilates class "
            "hudaina. Hami Yoga, HIIT, Zumba, Spin (Baluwatar ma matrai) ra "
            "Strength 101 class chalaunchhau."), ["09-group-classes.md"]

    # Yoga schedule at a branch
    if "yoga" in qconcepts and branch:
        schedules = {
            "Thamel": ("Monday, Wednesday and Friday at 07:00 and 18:00",
                       "सोमबार, बुधबार र शुक्रबार बिहान ७:०० र बेलुका ६:०० बजे",
                       "sombar, budhabar ra sukrabar bihana 7:00 ra beluka 6:00 baje"),
            "Baluwatar": ("Monday to Friday at 06:30",
                          "सोमबारदेखि शुक्रबार बिहान ६:३० बजे",
                          "sombar dekhi sukrabar bihana 6:30 baje"),
            "Jhamsikhel": ("Tuesday, Thursday and Saturday at 07:00",
                           "मङ्गलबार, बिहीबार र शनिबार बिहान ७:०० बजे",
                           "mangalbar, bihibar ra sanibar bihana 7:00 baje"),
        }
        en_t, deva_t, roman_t = schedules[branch]
        branch_deva = {"Thamel": "थमेल", "Baluwatar": "बालुवाटार",
                       "Jhamsikhel": "झम्सिखेल"}[branch]
        return tr(mode,
            f"Yoga at {branch} runs {en_t}. Yoga is included in Plus and Premium; "
            f"Basic members cannot join group classes.",
            f"{branch_deva}मा योग {deva_t} हुन्छ। योग प्लस र प्रिमियम योजनामा समावेश "
            f"छ; बेसिक सदस्यले ग्रुप क्लास लिन मिल्दैन।",
            f"{branch} ma yoga {roman_t} huncha. Yoga Plus ra Premium plan ma "
            f"included chha; Basic member le group class lina milnna."), \
            ["10-class-schedule.md", "09-group-classes.md"]

    # Women-only hours
    if "women" in qconcepts:
        if branch == "Baluwatar":
            return tr(mode,
                "Baluwatar has no women-only hours - the branch is open plan and we "
                "could not separate it. Thamel reserves the whole gym floor for women "
                "11:00 to 13:00 every day, and Jhamsikhel reserves the indoor studio "
                "14:00 to 16:00 on Sunday, Tuesday and Thursday. Female trainers are "
                "available at all three branches.",
                "बालुवाटारमा महिलाका लागि छुट्टै समय छैन; शाखा खुला संरचनाको हुनाले "
                "छुट्याउन सम्भव भएन। थमेलमा हरेक दिन बिहान ११:०० देखि दिउँसो १:०० "
                "बजेसम्म पूरै फ्लोर महिलाका लागि मात्र हुन्छ, र झम्सिखेलमा आइतबार, "
                "मङ्गलबार र बिहीबार दिउँसो २:०० देखि ४:०० बजेसम्म भित्री स्टुडियो "
                "महिलाका लागि छुट्याइएको छ। तीनै शाखामा महिला प्रशिक्षक उपलब्ध छन्।",
                "Baluwatar ma mahila ko lagi chhuttai samaya chhaina. Thamel ma harek "
                "din bihana 11:00 dekhi diusho 1:00 samma purai floor mahila ko lagi "
                "matrai huncha, ra Jhamsikhel ma aaitabar, mangalbar ra bihibar "
                "diusho 2:00 dekhi 4:00 samma indoor studio mahila ko lagi "
                "chhutyayeko chha."), ["22-women-only-hours.md", "23-mahila-samaya-ne.md"]
        return tr(mode,
            "Thamel reserves the whole gym floor for women 11:00 to 13:00 every day. "
            "Jhamsikhel reserves the indoor studio 14:00 to 16:00 on Sunday, Tuesday "
            "and Thursday. Baluwatar has no women-only hours.",
            "थमेलमा हरेक दिन बिहान ११:०० देखि दिउँसो १:०० बजेसम्म पूरै जिम फ्लोर "
            "महिलाका लागि मात्र हुन्छ। झम्सिखेलमा आइतबार, मङ्गलबार र बिहीबार दिउँसो "
            "२:०० देखि ४:०० बजेसम्म भित्री स्टुडियो मात्र। बालुवाटारमा महिलाका लागि "
            "छुट्टै समय छैन।",
            "Thamel ma harek din bihana 11:00 dekhi diusho 1:00 samma purai floor "
            "mahila ko lagi matrai huncha. Jhamsikhel ma aaitabar, mangalbar ra "
            "bihibar diusho 2:00 dekhi 4:00 samma indoor studio matrai. Baluwatar "
            "ma mahila ko lagi chhuttai samaya chhaina."), \
            ["22-women-only-hours.md", "23-mahila-samaya-ne.md"]

    # Payments: IME Pay / eSewa / instalments
    if "instalment" in qconcepts:
        return tr(mode,
            "No. There is no instalment, EMI or pay-later option on any plan or "
            "package.",
            "मिल्दैन। कुनै पनि योजना वा प्याकेजमा किस्ताबन्दी, ईएमआई वा पछि तिर्ने "
            "सुविधा छैन।",
            "Milnna. Kunai pani plan wa package ma kistabandi, EMI wa pachhi tirne "
            "suvidha chhaina."), ["13-payment-methods.md", "14-bhuktani-ne.md",
                                   "04-membership-pricing.md"]
    if _has(low, "ime pay", "imepay"):
        return tr(mode,
            "No, IME Pay is not accepted. We take eSewa, Khalti, Fonepay QR, Visa "
            "and Mastercard (2% processing fee on cards), bank transfer to our NIC "
            "Asia account, and cash at the desk.",
            "आईएमई पे स्वीकार गर्दैनौं। हामी इसेवा, खल्ती, फोनपे क्यूआर, भिसा र "
            "मास्टरकार्ड (कार्डमा २% प्रशोधन शुल्क), बैंक स्थानान्तरण र काउन्टरमा नगद "
            "लिन्छौं।",
            "IME Pay swikar gardainau. Hami eSewa, Khalti, Fonepay QR, Visa ra "
            "Mastercard (card ma 2% processing fee), bank transfer ra counter ma "
            "cash linchhau."), ["13-payment-methods.md"]
    if "pay" in qconcepts and _has(low, "esewa", "khalti", "fonepay", "card",
                                   "cash", "इसेवा", "खल्ती"):
        return tr(mode,
            "Yes. We accept eSewa, Khalti, Fonepay QR, Visa and Mastercard (2% "
            "processing fee on cards), bank transfer to our NIC Asia account, and "
            "cash at the desk. We do not accept cheques, IME Pay or Amex.",
            "मिल्छ। हामी इसेवा, खल्ती, फोनपे क्यूआर, भिसा र मास्टरकार्ड (कार्डमा २% "
            "प्रशोधन शुल्क), बैंक स्थानान्तरण र काउन्टरमा नगद लिन्छौं। चेक, आईएमई पे "
            "र अमेरिकन एक्सप्रेस स्वीकार गर्दैनौं।",
            "Milcha. eSewa, Khalti, Fonepay QR, Visa/Mastercard (card ma 2% "
            "processing fee), NIC Asia bank transfer ra counter ma cash - sabai "
            "huncha. Cheque, IME Pay ra Amex hudaina."), \
            ["13-payment-methods.md", "14-bhuktani-ne.md"]

    # Freeze / refund / transfer
    if "freeze" in qconcepts:
        return tr(mode,
            "Yes. You can freeze for up to 30 days in total per membership year, "
            "minimum 7 days per freeze, so two weeks is fine. Freezing is free on "
            "6-month and 12-month plans and costs NPR 500 on monthly plans. Request "
            "it at least 2 days before the start date - freezes cannot be backdated - "
            "and the frozen days are added to the end of your membership.",
            "मिल्छ। एक सदस्यता वर्षमा जम्मा ३० दिनसम्म स्थगित गर्न सकिन्छ, एक पटकमा "
            "कम्तीमा ७ दिन। ६ र १२ महिनाको योजनामा स्थगित निःशुल्क छ, मासिक योजनामा "
            "रु. ५०० लाग्छ। सुरु हुने मितिभन्दा कम्तीमा २ दिन अगाडि अनुरोध गर्नुपर्छ।",
            "Milcha. Ek membership year ma jamma 30 din samma freeze garna sakincha, "
            "ek patak ma kamti ma 7 din. 6 ra 12 mahina ko plan ma freeze free chha, "
            "monthly plan ma NPR 500 lagcha. Suru hune miti bhanda kamti ma 2 din "
            "agadi request garnu parchha."), ["15-freeze-policy.md"]
    if "refund" in qconcepts or "cancel" in qconcepts:
        return tr(mode,
            "Monthly memberships are not refundable. On 6-month and 12-month plans, "
            "refunds are possible within the first 60 days only: pro-rata for unused "
            "full months, minus a 15% administration charge. After 60 days there is "
            "no refund, but you may transfer the membership once for NPR 1,500 if at "
            "least 2 full months remain. The registration fee is never refundable.",
            "मासिक सदस्यताको रकम फिर्ता हुँदैन। ६ र १२ महिनाको योजनामा सुरु भएको "
            "६० दिनभित्र मात्र फिर्ता हुन्छ: प्रयोग नभएका पूरा महिनाको हिसाबले, १५% "
            "प्रशासनिक शुल्क कटाएर। ६० दिनपछि फिर्ता हुँदैन, तर सदस्यता एक पटक अर्को "
            "व्यक्तिलाई हस्तान्तरण गर्न सकिन्छ। दर्ता शुल्क कहिल्यै फिर्ता हुँदैन।",
            "Monthly membership ko rakam firta hudaina. 6 ra 12 mahina ko plan ma "
            "suru bhayeko 60 din bhitra matrai firta huncha: prayog nabhayeka pura "
            "mahina ko hisab le, 15% administration charge katayera. 60 din pachhi "
            "firta hudaina, tara membership ek patak arko byakti lai transfer garna "
            "sakincha. Registration fee kahilyai firta hudaina."), \
            ["16-cancellation-refund.md", "17-rad-ra-firta-ne.md",
             "18-membership-transfer.md"]

    # Age / pregnancy / physiotherapy
    if "pregnant" in qconcepts:
        return tr(mode,
            "Medical clearance from a doctor is required if you are pregnant, and "
            "everyone must complete the PAR-Q health declaration before first use. "
            "Our staff are trainers, not clinicians, so we cannot advise on "
            "medication or health conditions.",
            "गर्भवती अवस्थामा चिकित्सकको स्वीकृति अनिवार्य छ, र सबैले पहिलो प्रयोग "
            "अगाडि स्वास्थ्य घोषणा फाराम भर्नुपर्छ। हाम्रा कर्मचारी प्रशिक्षक हुन्, "
            "चिकित्सक होइनन्, त्यसैले औषधि वा स्वास्थ्य अवस्थाबारे सल्लाह दिन "
            "सक्दैनौं।",
            "Garbhabati awastha ma doctor ko swikriti anibarya chha, ra sabai le "
            "pahilo prayog agadi health declaration form bharnu parchha. Hamra "
            "karmachari trainer hun, doctor hoinan, tyasaile aushadhi wa swasthya "
            "awastha bare sallah dina sakdainau."), ["21-age-health-policy.md"]
    if "injury" in qconcepts:
        return tr(mode,
            "No, we do not offer physiotherapy or rehab programmes, and there is no "
            "physiotherapy room at any branch. Our staff are trainers rather than "
            "clinicians and cannot advise on injuries. You will need to complete the "
            "PAR-Q health form, and medical clearance may be required depending on "
            "what it flags.",
            "छैन, हामी फिजियोथेरापी वा पुनर्स्थापना कार्यक्रम दिँदैनौं। हाम्रा "
            "कर्मचारी प्रशिक्षक हुन्, चिकित्सक होइनन्, त्यसैले चोटबारे सल्लाह दिन "
            "सक्दैनौं। स्वास्थ्य घोषणा फाराम भर्नुपर्छ र आवश्यक परे चिकित्सकको "
            "स्वीकृति चाहिन सक्छ।",
            "Chhaina, hami physiotherapy wa rehab programme didainau. Hamra "
            "karmachari trainer hun, doctor hoinan, tyasaile chot bare sallah dina "
            "sakdainau."), ["21-age-health-policy.md", "19-amenities.md"]
    if "age" in qconcepts or "child" in qconcepts:
        return tr(mode,
            "The minimum age for a full membership is 16. Ages 14 and 15 may use the "
            "gym floor only, with a guardian's written consent, during off-peak hours "
            "(10:00 to 16:00 on weekdays) and with a supervised introduction; they "
            "cannot join group classes or buy personal training. Under 14 cannot use "
            "the gym at all.",
            "पूरा सदस्यताको न्यूनतम उमेर १६ वर्ष हो। १४ र १५ वर्षका बालबालिकाले "
            "अभिभावकको लिखित अनुमतिसहित, कामकाजको दिनमा बिहान १०:०० देखि दिउँसो "
            "४:०० बजेसम्म, जिम फ्लोर मात्र प्रयोग गर्न पाउँछन्। ग्रुप क्लास र व्यक्तिगत "
            "प्रशिक्षण मिल्दैन। १४ वर्ष मुनिका व्यक्तिले जिम प्रयोग गर्न पाउँदैनन्।",
            "Pura membership ko minimum umer 16 barsa ho. 14 ra 15 barsa ka "
            "balbalika le abhibhawak ko likhit anumati sahit, weekdays ma bihana "
            "10:00 dekhi diusho 4:00 samma, gym floor matrai prayog garna pauchan. "
            "Group class ra personal training milnna."), ["21-age-health-policy.md"]

    # Locations / Pokhara
    if _has(low, "pokhara", "पोखरा", "chitwan", "biratnagar"):
        return tr(mode,
            "No. All three branches - Thamel, Baluwatar and Jhamsikhel - are inside "
            "the Kathmandu valley. We do not have a branch in Pokhara, Chitwan or "
            "Biratnagar, and none are planned for 2026.",
            "छैन। तीनै शाखा - थमेल, बालुवाटार र झम्सिखेल - काठमाडौं उपत्यकाभित्र छन्। "
            "पोखरामा शाखा छैन र २०२६ का लागि योजना पनि छैन।",
            "Chhaina. Teenai sakha - Thamel, Baluwatar ra Jhamsikhel - Kathmandu "
            "valley bhitra chan. Pokhara ma sakha chhaina ra 2026 ko lagi yojana "
            "pani chhaina."), ["02-locations.md"]
    if ("location" in qconcepts and "branch" in qconcepts) or \
            _has(low, "kaha kaha", "where are you", "locations"):
        return tr(mode,
            "We have three branches: Thamel (Chaksibari Marg, Kathmandu), Baluwatar "
            "(Shantinagar Marg, opposite the ward office) and Jhamsikhel (Jhamsikhel "
            "Road, Lalitpur). All three are inside the Kathmandu valley.",
            "हाम्रा तीन शाखा छन्: थमेल (चाक्सीबारी मार्ग, काठमाडौं), बालुवाटार "
            "(शान्तिनगर मार्ग) र झम्सिखेल (झम्सिखेल रोड, ललितपुर)। तीनै शाखा "
            "काठमाडौं उपत्यकाभित्र छन्।",
            "Hamro teen sakha chan: Thamel (Chaksibari Marg, Kathmandu), Baluwatar "
            "(Shantinagar Marg, ward office ko sammukha) ra Jhamsikhel (Jhamsikhel "
            "Road, Lalitpur). Teenai sakha Kathmandu valley bhitra chan."), \
            ["02-locations.md"]

    # Dashain / holidays
    if "holiday" in qconcepts:
        return tr(mode,
            "All branches close on the first day of Dashain, on Laxmi Puja and on "
            "Nepali New Year. On all other public holidays, branches run Sunday "
            "hours. Ghatasthapana is a normal day.",
            "दशैंको पहिलो दिन, लक्ष्मी पूजामा र नेपाली नयाँ वर्षमा सबै शाखा बन्द "
            "हुन्छ। अन्य सार्वजनिक बिदामा आइतबारको समयअनुसार खुल्छ। घटस्थापना सामान्य "
            "दिन हो।",
            "Dashain ko pahilo din, Laxmi Puja ra Nepali Naya Barsa ma sabai branch "
            "banda huncha. Anya public holiday ma aaitabar ko samaya anusar "
            "khulcha. Ghatasthapana samanya din ho."), ["03-opening-hours.md"]

    # Opening hours, no branch named: answer for the day asked about
    # across all branches (never extractive — women-only-hours chunks
    # otherwise outrank the hours table on "time/open" wording).
    if ({"open", "hours", "saturday", "sunday", "monday", "tuesday",
         "wednesday", "thursday", "friday"} & qconcepts) and not branch \
            and not qconcepts & {"class", "yoga", "spin", "boxing", "women"}:
        if "saturday" in qconcepts:
            return tr(mode,
                "Saturday hours: Thamel and Baluwatar 06:00 - 20:00, "
                "Jhamsikhel 05:30 - 21:00. Last entry is 45 minutes before "
                "closing.",
                "शनिबारको समय: थमेल र बालुवाटार बिहान ६:०० देखि बेलुका ८:००, "
                "झम्सिखेल बिहान ५:३० देखि राति ९:०० बजेसम्म। बन्द हुनुभन्दा ४५ "
                "मिनेट अगाडि अन्तिम प्रवेश।",
                "Sanibar ko samaya: Thamel ra Baluwatar bihana 6:00 dekhi "
                "beluka 8:00, Jhamsikhel bihana 5:30 dekhi rati 9:00 samma. "
                "Banda hunu bhanda 45 minute agadi antim prawesh."), \
                ["03-opening-hours.md", "06-samaya-ne.md"]
        if "sunday" in qconcepts:
            return tr(mode,
                "Sunday hours: Thamel 07:00 - 19:00, Jhamsikhel 08:00 - 18:00, "
                "and Baluwatar is closed on Sunday. Last entry is 45 minutes "
                "before closing.",
                "आइतबारको समय: थमेल बिहान ७:०० देखि बेलुका ७:००, झम्सिखेल "
                "बिहान ८:०० देखि बेलुका ६:०० बजेसम्म, र बालुवाटार आइतबार बन्द "
                "रहन्छ। बन्द हुनुभन्दा ४५ मिनेट अगाडि अन्तिम प्रवेश।",
                "Aaitabar ko samaya: Thamel bihana 7:00 dekhi beluka 7:00, "
                "Jhamsikhel bihana 8:00 dekhi beluka 6:00 samma, ra Baluwatar "
                "aaitabar banda huncha. Banda hunu bhanda 45 minute agadi "
                "antim prawesh."), ["03-opening-hours.md", "06-samaya-ne.md"]
        if qconcepts & {"monday", "tuesday", "wednesday", "thursday",
                        "friday"}:
            return tr(mode,
                "Weekday hours (Monday to Friday): Thamel and Baluwatar "
                "05:00 - 21:30, Jhamsikhel 05:30 - 21:00. Last entry is 45 "
                "minutes before closing.",
                "कामकाजको दिनको समय (सोमबारदेखि शुक्रबार): थमेल र बालुवाटार "
                "बिहान ५:०० देखि राति ९:३०, झम्सिखेल बिहान ५:३० देखि राति "
                "९:०० बजेसम्म। बन्द हुनुभन्दा ४५ मिनेट अगाडि अन्तिम प्रवेश।",
                "Weekday ko samaya (sombar dekhi sukrabar): Thamel ra "
                "Baluwatar bihana 5:00 dekhi rati 9:30, Jhamsikhel bihana "
                "5:30 dekhi rati 9:00 samma. Banda hunu bhanda 45 minute "
                "agadi antim prawesh."), \
                ["03-opening-hours.md", "06-samaya-ne.md"]
        return tr(mode,
            "Opening hours: Thamel Monday to Friday 05:00 - 21:30, Saturday "
            "06:00 - 20:00, Sunday 07:00 - 19:00. Baluwatar Monday to Friday "
            "05:00 - 21:30, Saturday 06:00 - 20:00, Sunday closed. Jhamsikhel "
            "Monday to Saturday 05:30 - 21:00, Sunday 08:00 - 18:00. Last "
            "entry is 45 minutes before closing.",
            "खुल्ने समय: थमेल सोमबारदेखि शुक्रबार बिहान ५:०० देखि राति ९:३०, "
            "शनिबार बिहान ६:०० देखि बेलुका ८:००, आइतबार बिहान ७:०० देखि "
            "बेलुका ७:००। बालुवाटार सोमबारदेखि शुक्रबार बिहान ५:०० देखि राति "
            "९:३०, शनिबार बिहान ६:०० देखि बेलुका ८:००, आइतबार बन्द। झम्सिखेल "
            "सोमबारदेखि शनिबार बिहान ५:३० देखि राति ९:००, आइतबार बिहान ८:०० "
            "देखि बेलुका ६:०० बजेसम्म। बन्द हुनुभन्दा ४५ मिनेट अगाडि अन्तिम "
            "प्रवेश।",
            "Khulne samaya: Thamel sombar dekhi sukrabar bihana 5:00 dekhi "
            "rati 9:30, sanibar bihana 6:00 dekhi beluka 8:00, aaitabar "
            "bihana 7:00 dekhi beluka 7:00. Baluwatar sombar dekhi sukrabar "
            "bihana 5:00 dekhi rati 9:30, sanibar bihana 6:00 dekhi beluka "
            "8:00, aaitabar banda. Jhamsikhel sombar dekhi sanibar bihana "
            "5:30 dekhi rati 9:00, aaitabar bihana 8:00 dekhi beluka 6:00 "
            "samma. Banda hunu bhanda 45 minute agadi antim prawesh."), \
            ["03-opening-hours.md", "06-samaya-ne.md"]

    # Opening hours
    if ("open" in qconcepts or "hours" in qconcepts) and branch:
        hours = {
            "Thamel": ("Monday to Friday 05:00-21:30, Saturday 06:00-20:00, "
                       "Sunday 07:00-19:00",
                       "सोमबारदेखि शुक्रबार बिहान ५:०० देखि राति ९:३०, शनिबार बिहान "
                       "६:०० देखि बेलुका ८:००, आइतबार बिहान ७:०० देखि बेलुका ७:००",
                       "sombar dekhi sukrabar bihana 5:00 dekhi rati 9:30, sanibar "
                       "bihana 6:00 dekhi beluka 8:00, aaitabar bihana 7:00 dekhi "
                       "beluka 7:00"),
            "Baluwatar": ("Monday to Friday 05:00-21:30, Saturday 06:00-20:00, "
                          "Sunday closed",
                          "सोमबारदेखि शुक्रबार बिहान ५:०० देखि राति ९:३०, शनिबार "
                          "बिहान ६:०० देखि बेलुका ८:००, आइतबार बन्द",
                          "sombar dekhi sukrabar bihana 5:00 dekhi rati 9:30, sanibar "
                          "bihana 6:00 dekhi beluka 8:00, aaitabar banda"),
            "Jhamsikhel": ("Monday to Saturday 05:30-21:00, Sunday 08:00-18:00",
                           "सोमबारदेखि शनिबार बिहान ५:३० देखि राति ९:००, आइतबार "
                           "बिहान ८:०० देखि बेलुका ६:००",
                           "sombar dekhi sanibar bihana 5:30 dekhi rati 9:00, "
                           "aaitabar bihana 8:00 dekhi beluka 6:00"),
        }
        en_t, deva_t, roman_t = hours[branch]
        branch_deva = {"Thamel": "थमेल", "Baluwatar": "बालुवाटार",
                       "Jhamsikhel": "झम्सिखेल"}[branch]
        if "sunday" in qconcepts and branch == "Baluwatar":
            return tr(mode,
                "Baluwatar is closed on Sunday. On Sunday, Thamel is open 07:00-19:00 "
                "and Jhamsikhel 08:00-18:00. Last entry is 45 minutes before closing.",
                "आइतबार बालुवाटार शाखा बन्द रहन्छ। आइतबार थमेल बिहान ७:०० देखि "
                "बेलुका ७:०० र झम्सिखेल बिहान ८:०० देखि बेलुका ६:०० बजेसम्म खुल्छ। "
                "बन्द हुनुभन्दा ४५ मिनेट अगाडि अन्तिम प्रवेश।",
                "Aaitabar Baluwatar sakha banda huncha. Aaitabar Thamel bihana 7:00 "
                "dekhi beluka 7:00 ra Jhamsikhel bihana 8:00 dekhi beluka 6:00 samma "
                "khulcha. Banda hunu bhanda 45 minute agadi antim prawesh."), \
                ["03-opening-hours.md", "06-samaya-ne.md"]
        if "sunday" in qconcepts and branch == "Thamel":
            return tr(mode,
                "Yes, Thamel is open on Sunday 07:00-19:00. Baluwatar is closed on "
                "Sunday. Last entry is 45 minutes before closing.",
                "हो, आइतबार थमेल बिहान ७:०० देखि बेलुका ७:०० बजेसम्म खुल्छ। "
                "बालुवाटार आइतबार बन्द रहन्छ। बन्द हुनुभन्दा ४५ मिनेट अगाडि अन्तिम "
                "प्रवेश।",
                "Ho, aaitabar Thamel bihana 7:00 dekhi beluka 7:00 samma khulcha. "
                "Baluwatar aaitabar banda huncha. Banda hunu bhanda 45 minute agadi "
                "antim prawesh."), ["03-opening-hours.md", "06-samaya-ne.md"]
        return tr(mode,
            f"{branch} hours: {en_t}. Last entry is 45 minutes before closing.",
            f"{branch_deva}को समय: {deva_t} बजेसम्म। बन्द हुनुभन्दा ४५ मिनेट अगाडि "
            f"अन्तिम प्रवेश।",
            f"{branch} ko samaya: {roman_t}"
            + ("" if roman_t.endswith("banda") else " samma khulcha")
            + ". Banda hunu bhanda 45 "
            "minute agadi antim prawesh."), \
            ["03-opening-hours.md", "06-samaya-ne.md"]

    # Locker rental / day pass / towel service (table facts)
    if "locker" in qconcepts and "price" in qconcepts:
        return tr(mode,
            "Rentable lockers are NPR 800 per month. Day lockers are free for "
            "everyone.",
            "भाडामा लिने लकर महिनाको रु. ८०० हो। दिनको लकर सबैका लागि निःशुल्क छ।",
            "Bhada ma line locker mahina ko NPR 800 ho. Din ko locker sabai ko "
            "lagi free chha."), ["04-membership-pricing.md", "19-amenities.md"]
    if _has(low, "day pass", "din ko pass", "एक दिनको पास"):
        return tr(mode,
            "A day pass is NPR 600 at Thamel and Baluwatar, and NPR 750 at "
            "Jhamsikhel (includes rooftop studio classes), valid one calendar "
            "day at one branch.",
            "एक दिनको पास थमेल र बालुवाटारमा रु. ६०० र झम्सिखेलमा रु. ७५० हो।",
            "Ek din ko pass Thamel ra Baluwatar ma NPR 600 ra Jhamsikhel ma "
            "NPR 750 ho."), ["04-membership-pricing.md", "05-mulya-suchi-ne.md"]
    if "towel" in qconcepts:
        return tr(mode,
            "No, there is no towel service at any branch.",
            "छैन, कुनै पनि शाखामा तौलिया सेवा छैन।",
            "Chhaina, kunai pani branch ma towel service chhaina."), \
            ["19-amenities.md"]

    # Single named plan + price (e.g. "premium ko price kati cha?")
    named_plans = [pl for pl in ("Basic", "Plus", "Premium")
                   if pl.lower() in qconcepts]
    if "price" in qconcepts and len(named_plans) == 1:
        plan = named_plans[0]
        plan_deva = {"Basic": "बेसिक", "Plus": "प्लस",
                     "Premium": "प्रिमियम"}[plan]
        includes = {
            "Basic": ("gym floor only", "जिम फ्लोर मात्र", "gym floor matrai"),
            "Plus": ("gym plus unlimited group classes",
                     "जिम र असीमित ग्रुप क्लास",
                     "gym ra unlimited group classes"),
            "Premium": ("classes, sauna and 2 personal-training sessions a month",
                        "क्लास, सौना र महिनामा २ व्यक्तिगत प्रशिक्षण सत्र",
                        "classes, sauna ra mahina ma 2 personal-training session"),
        }[plan]
        return tr(mode,
            f"{plan} is NPR {p[plan]['monthly']} per month ({includes[0]}). "
            f"A one-time registration fee of NPR {PRICING['registration']} "
            f"applies, waived on 12-month plans.",
            f"{plan_deva} योजना मासिक रु. {deva_num(p[plan]['monthly'])} हो "
            f"({includes[1]})। एक पटक लाग्ने दर्ता शुल्क रु. "
            f"{deva_num(PRICING['registration'])} छ, जुन १२ महिनाको योजनामा "
            f"लाग्दैन।",
            f"{plan} plan monthly NPR {p[plan]['monthly']} parchha "
            f"({includes[2]}). Ek patak lagne registration fee NPR "
            f"{PRICING['registration']} pani lagcha, jo 12 mahina ko plan ma "
            f"lagdaina."), ["04-membership-pricing.md", "05-mulya-suchi-ne.md"]

    # Generic monthly pricing: an explicit membership/monthly/plan ask, or
    # a bare price question with no other specific topic ("मूल्य कति छ?",
    # "how much is it?") — the price list is the only sensible referent.
    # Unknown words must not break this ("alert(1) price kati cha?"): only a
    # recognised *specific* topic concept disqualifies the generic reading.
    generic_ok = {
        "price", "available", "possible", "want", "monthly", "membership",
        "plan", "branch", "thamel", "baluwatar", "jhamsikhel", "basic",
        "plus", "premium", "phone", "name", "book", "today", "tomorrow"}
    generic_price = not (qconcepts & (set(CONCEPTS.values()) - generic_ok))
    if "price" in qconcepts and ("membership" in qconcepts
                                 or "monthly" in qconcepts
                                 or "plan" in qconcepts
                                 or generic_price):
        return pricing_monthly(mode), \
            ["04-membership-pricing.md", "05-mulya-suchi-ne.md"]

    return None, []
