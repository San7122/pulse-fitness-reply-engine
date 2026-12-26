# Label audit — conversations.jsonl vs kb/

Records checked: 60. Findings: 4.

## c009: phone label violates profile rule (10 digits, starts 97/98)

Evidence: 7781920334 in message: 'Order id 7781920334 - I paid yesterday but my membership still shows inactive.'

## c030: kb_answerable=true but kb_doc_ids is empty

Evidence: tags=['account-specific', 'ambiguous-number'] message='मेरो सदस्यता नम्बर PF-20481 हो, कति दिन बाँकी छ?' reference='तपाईंको सदस्यता अझै ४२ दिन बाँकी छ।'

## c041: reference_answer prices Plus at 4,500, which is not in Plus's row in kb/04 (['14000', '25000', '44000', '5200'])

Evidence: Monthly: Basic NPR 3,500, Plus NPR 4,500, Premium NPR 8,500. Registration fee NPR 1,000 one time, waived on 12-month plans.

## c059: reference_answer claims all five Dashain days closed; kb/03-opening-hours.md says only the first day closes and other public holidays run Sunday hours

Evidence: Dashain ko sabai paanch din sabai branch banda huncha.

## Interpretation

- c009: the labelled phone is an order id (starts 77, not a Nepali mobile). Correct label: phone=null. Extracting it would be exactly the false-positive lead the task warns about.
- c030: account-specific balance question labelled answerable with an invented reference answer (42 days). Correct label: kb_answerable=false; a grounded bot must refuse/escalate.
- c041: reference price for Plus (NPR 4,500) contradicts kb/04 and kb/05 (NPR 5,200).
- c059: reference answer overstates Dashain closure (all five days) against kb/03 (first day only).

Eval reports metrics against the original labels and against corrected labels (c009 phone=null, c030 kb_answerable=false). c041/c059 reference errors do not change any metric denominator; they are recorded here so nobody tunes the engine to reproduce them.
