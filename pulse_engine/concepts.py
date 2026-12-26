"""Multilingual concept map and stopwords — data, not logic.

Each canonical concept lists its surface forms in English, Devanagari and
romanized Nepali (including common spelling variants). Collapsing them to
one token before retrieval is the entire multilingual layer: ``kati``,
``मूल्य`` and ``price`` must find the same pricing table. Keeping the table
in its own module means adding a spelling variant is a one-line data change
that a reviewer can audit without reading retrieval code.
"""
from __future__ import annotations

# Surface form -> canonical concept. This is the multilingual layer: the same
# concept written in English, Devanagari or romanized Nepali (with spelling
# variants) collapses to one token before BM25 ever sees it.
CONCEPTS: dict[str, str] = {}


def _concept(canonical: str, *forms: str) -> None:
    for f in forms:
        CONCEPTS[f] = canonical


_concept("price", "much", "price", "prices", "cost", "charge", "charges", "fee", "fees",
         "kati", "mulya", "shulka", "sulka", "parcha", "parchha", "lagcha",
         "lagchha", "कति", "मूल्य", "शुल्क", "पर्छ", "लाग्छ", "रु")
_concept("monthly", "monthly", "month", "mahina", "mahinako", "महिना", "महिनाको", "मासिक")
_concept("membership", "membership", "sadasyata", "सदस्यता", "join", "joining",
         "bharna", "भर्ना")
_concept("branch", "branch", "branches", "sakha", "shakha", "शाखा", "शाखामा", "शाखाको")
_concept("sauna", "sauna", "saunaa", "सौना")
_concept("open", "open", "opens", "opening", "khulcha", "khulchha", "khulla",
         "खुल्छ", "खुल्ने", "खुला")
_concept("hours", "hours", "hour", "time", "samaya", "baje", "समय", "बजे", "बजेसम्म")
_concept("sunday", "sunday", "aaitabar", "aitabar", "आइतबार")
_concept("monday", "monday", "somabar", "सोमबार", "सोमबारदेखि")
_concept("tuesday", "tuesday", "mangalbar", "मङ्गलबार")
_concept("wednesday", "wednesday", "budhabar", "बुधबार")
_concept("thursday", "thursday", "bihibar", "बिहीबार")
_concept("friday", "friday", "sukrabar", "शुक्रबार", "शुक्रबारसम्म")
_concept("saturday", "saturday", "sanibar", "शनिबार")
_concept("trial", "trial", "parikshan", "परीक्षण", "nishulka", "निःशुल्क")
_concept("class", "class", "classes", "कक्षा", "क्लास")
_concept("discount", "discount", "chhut", "छुट", "offer", "अफर")
_concept("student", "student", "students", "bidhyarthi", "विद्यार्थी", "college")
_concept("pay", "accept", "accepted", "pay", "payment", "payments", "tirna", "tirne", "bhuktani",
         "तिर्न", "भुक्तानी", "काटियो")
_concept("instalment", "instalment", "instalments", "installment", "emi",
         "kista", "kistabandi", "किस्ता", "किस्तामा", "किस्ताबन्दी")
_concept("parking", "parking", "park", "पार्किङ", "पार्किङ्ग", "पार्किंग",
         "पार्किङमा", "पार्किङ्गमा")
_concept("thamel", "thamel", "थमेल", "थामेल", "थमेलमा", "थामेलमा",
         "थमेलको", "थामेलको")
_concept("baluwatar", "baluwatar", "बालुवाटार", "बालुवाटारमा", "बालुवाटारको")
_concept("jhamsikhel", "jhamsikhel", "झम्सिखेल", "झम्सिखेलमा", "झम्सिखेलको")
_concept("car", "car", "गाडी")
_concept("women", "women", "woman", "female", "mahila", "महिला", "महिलाका",
         "महिलाहरूका", "महिलाहरूको", "महिलाको", "महिलालाई", "महिलाहरू")
_concept("refund", "refund", "refunds", "firta", "फिर्ता", "रद्द")
_concept("cancel", "cancel", "cancellation", "radda")
_concept("freeze", "freeze", "freezing", "pause", "sthagit", "स्थगित")
_concept("transfer", "transfer", "hastantaran", "हस्तान्तरण")
_concept("trainer", "trainer", "trainers", "pt", "prashikshak", "प्रशिक्षक", "training",
         "प्रशिक्षण", "व्यक्तिगत")
_concept("session", "session", "sessions", "satra", "सत्र")
_concept("age", "age", "years", "year", "barsa", "barsha", "वर्ष", "वर्षको",
         "वर्षभन्दा", "वर्षमाथि", "उमेर", "उमेरको")
_concept("child", "child", "children", "kids", "son", "daughter", "chhora",
         "छोरा", "छोरालाई", "बालबालिका")
_concept("pregnant", "pregnant", "pregnancy", "garbhabati", "गर्भवती")
_concept("injury", "injury", "injured", "knee", "physiotherapy", "physio",
         "rehab", "घुँडा")
_concept("pool", "pool", "swimming", "swim", "पौडी")
_concept("steam", "steam", "plunge")
_concept("protein", "protein", "supplements", "supplement", "प्रोटिन", "सप्लिमेन्ट")
_concept("boxing", "boxing", "mma", "crossfit", "pilates", "बक्सिङ")
_concept("online", "online", "recorded", "ghar", "अनलाइन")
_concept("yoga", "yoga", "योग")
_concept("spin", "spin", "cycling", "bike")
_concept("corporate", "corporate", "company", "employees", "staff", "कर्पोरेट", "कर्मचारी")
_concept("referral", "referral", "refer", "friend", "sathi", "साथी", "रेफरल")
_concept("location", "where", "kaha", "kahaa", "address", "located", "कहाँ", "ठेगाना")
_concept("holiday", "holiday", "holidays", "dashain", "दशैं", "दशैँ", "bida")
_concept("available", "available", "cha", "chha", "chhan", "chan", "छ", "छन्",
         "chhaina", "chhain", "छैन", "hudaina", "हुँदैन")
_concept("possible", "possible", "milcha", "milchha", "milne", "मिल्छ", "मिल्ने",
         "milnna", "मिल्दैन")
_concept("want", "want", "chahanchu", "chahanchhu", "chahinchha", "चाहन्छु", "चाहिन्छ")
_concept("phone", "phone", "number", "nambar", "नम्बर", "फोन", "call", "सम्पर्क")
_concept("name", "name", "naam", "नाम")
_concept("book", "book", "booking", "बुकिङ", "बुक")
_concept("plan", "plan", "plans", "yojana", "योजना", "योजनामा", "योजनाको")
_concept("basic", "basic", "बेसिक")
_concept("plus", "plus", "प्लस")
_concept("premium", "premium", "प्रिमियम")
_concept("locker", "locker", "lockers", "लकर")
_concept("shower", "shower", "showers")
_concept("towel", "towel", "towels")
_concept("guest", "guest", "guests")
_concept("registration", "registration", "darta", "दर्ता")
_concept("health", "health", "medical", "doctor", "स्वास्थ्य", "चिकित्सक")
_concept("insurance", "insurance", "bima", "बीमा")
_concept("equipment", "equipment", "treadmill", "machine", "machines", "ट्रेडमिल")
_concept("wifi", "wifi", "internet", "password")
_concept("diet", "diet", "weight", "taul", "तौल", "डाइट")
_concept("accessible", "wheelchair", "lift", "accessible", "accessibility")
_concept("account", "account", "order", "inactive", "app", "card", "कार्ड")
_concept("manager", "manager", "म्यानेजर")
_concept("week", "week", "weeks", "hapta", "हप्ता")
_concept("day", "day", "days", "din", "दिन")
_concept("today", "today", "aaja", "आज")
_concept("tomorrow", "tomorrow", "bholi", "भोलि")
_concept("morning", "morning", "bihana", "बिहान")
_concept("evening", "evening", "beluka", "बेलुका", "साँझ")
_concept("night", "night", "rati", "राति")
_concept("closed", "closed", "close", "closes", "banda", "बन्द")

STOPWORDS = {
    # English
    "the", "a", "an", "is", "are", "am", "i", "me", "my", "you", "your", "we",
    "our", "it", "its", "to", "of", "in", "on", "at", "for", "and", "or", "if",
    "do", "does", "did", "can", "could", "will", "would", "please", "hi",
    "hello", "thanks", "thank", "sir", "madam", "there", "any", "what", "how",
    "when", "which", "who", "with", "without", "about", "get", "got", "have",
    "has", "had", "this", "that", "then", "than", "so", "also", "just", "ur",
    "u", "want", "like", "know", "tell", "give", "show", "one", "two",
    # romanized Nepali function words
    "ma", "ko", "ra", "ho", "hola", "lai", "le", "bata", "dekhi", "samma",
    "pani", "ki", "bhane", "bhayeko", "gareko", "garna", "garne", "bhayo",
    "mero", "meri", "tapai", "tapain", "tapaiko", "hamro", "hami", "yo",
    "tyo", "ani", "tara", "bhanchha", "bhaneko", "sune", "thiye", "chu",
    "chhu", "liyekochu", "liyekochhu", "chalauna", "aaune", "aaunu", "dinus",
    "na", "sanga", "sangai", "bhitra", "bahira", "mathi", "tala", "agadi",
    "pachhadi", "herna", "sodhnu", "sodhna", "bare", "lagi", "bhanda",
    # Devanagari function words
    "म", "मेरो", "तपाईं", "तपाईंको", "हाम्रो", "हामी", "को", "का", "की", "मा",
    "र", "हो", "छु", "गर्न", "गर्ने", "गर्नुहोस्", "भने", "पनि", "के", "कुन",
    "कसरी", "कहिले", "किन", "लाई", "ले", "बाट", "देखि", "सम्म", "यो", "त्यो",
    "अनि", "तर", "नमस्ते", "कृपया", "धन्यवाद", "हुन्छ", "हुने", "भयो", "गर्छु",
    "सोध्न", "बारे", "लागि", "भन्दा", "आउने", "दिनुहोस्", "सँग", "भित्र",
    "बाहिर", "माथि", "अगाडि", "पछाडि", "सुनेको", "थिएँ", "लिएको",
}

_concept("couple", "couple", "jodi", "जोडी", "wife", "husband", "श्रीमती", "श्रीमान्")
_concept("gift", "gift", "voucher", "vouchers", "उपहार", "भाउचर")
_concept("cheque", "cheque", "cheques", "check", "चेक", "चेकबाट", "चेकको")
_concept("contact", "contact", "email", "इमेल", "whatsapp", "viber", "landline")
_concept("job", "job", "jobs", "hiring", "vacancy", "vacancies", "career",
         "careers", "जागिर", "रोजगार")
_concept("remaining", "left", "remaining", "baaki", "बाँकी", "बाकी")
