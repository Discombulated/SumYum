# India-first language and voice integration plan

## Product thesis

A restaurant reservation assistant in India must handle native scripts, romanized text, code-mixing, local names, and speech. "Translate everything to English" is not a safe architecture: it can corrupt names, addresses, times, phone numbers, and booking codes.

## Proposed pipeline

```
Voice input -- Saaras ASR --+
                            |
Text input -----------------+--> entity-safe normalization --> agent/tools
                            |                                 |
                            +<-- Mayura translation (optional)|
                                                              v
User language <--- response localization <--- canonical result
        |
        +--- Bulbul TTS (optional voice response)
```

## Canonical entities

Keep these typed and independent from display language:
- city / area / restaurant names: original string plus normalized lookup key;
- date: ISO-8601 date;
- time: 24-hour local time and explicit timezone;
- party size: integer;
- budget: integer INR;
- phone: opaque string, never numerically translated;
- reservation code: opaque identifier.

## Sarvam APIs to evaluate

- Saaras v4: ASR for 22 Indian languages + English, including code-mix and telephony audio.
- Mayura: conversational translation, including colloquial/code-mixed and roman-script output.
- Bulbul v4 Flash: spoken responses in 11 languages.
- Sarvam 105B Conversations: optional Indic dialogue reasoning backend.

The adapters are not implemented in this release. Add them only with a real API key, explicit consent for audio processing, and tests proving entity preservation.

## Initial language test matrix

| Language / style | Input example | Critical entities to preserve |
|---|---|---|
| Bengali | কলকাতায় পার্ক স্ট্রিটে বাংলা খাবার খুঁজুন | Kolkata, Park Street, Bengali cuisine |
| Hindi + English | कल 7 pm पर 4 लोगों के लिए table book करना है | tomorrow, 19:00, party size 4 |
| Hinglish | Koramangala mein 8 baje 5 log ke liye table chahiye | Koramangala, 20:00, party size 5 |
| Tamil + English | நாளைக்கு 7 pm 2 பேருக்கு table வேண்டும் | tomorrow, 19:00, party size 2 |
| Romanized Bengali | kal Park Street e 6 jon er jonno table chai | Park Street, tomorrow, party size 6 |

This matrix is a test plan, not a claim that these language flows currently pass.
