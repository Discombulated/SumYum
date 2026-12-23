# India-first language and voice integration

## Product thesis

A restaurant reservation assistant in India must handle native scripts, romanized text, code-mixing, local names, and speech. "Translate everything to English" is not a safe architecture: it can corrupt names, addresses, times, phone numbers, and booking codes.

## Implemented voice path (push-to-talk prototype)

```
Microphone recording --> Saaras v4 (codemix ASR)
                                |
                                v
                       SumYum Agent + tools
                                |
                                v
                 Sarvam Instant Voice Cloning (Beta)
                                |
                                v
                      Spoken response in user's voice
```

- `sumyum/sarvam_voice.py` wraps the official `sarvamai` SDK.
- Saaras v4 transcribes short recorded clips (up to the REST endpoint's 30-second limit) in code-mixed mode.
- The Streamlit sidebar lets the owner record a 10–15-second voice reference and explicitly consent before creating a saved voice clone.
- The returned `voice_id` can be persisted as `SARVAM_VOICE_ID`; generated replies use that voice.
- The user can keep NVIDIA as the LLM provider and use Sarvam only for ASR and voice generation.
- Automated tests mock the SDK; live provider behaviour still requires a valid Sarvam key and an actual recording.

## Canonical entities

Keep these typed and independent from display language:
- city / area / restaurant names: original string plus normalized lookup key;
- date: ISO-8601 date;
- time: 24-hour local time and explicit timezone;
- party size: integer;
- budget: integer INR;
- phone: opaque string, never numerically translated;
- reservation code: opaque identifier.

## Sarvam APIs

- Saaras v4: speech recognition for 23 languages (22 Indian languages + English), including code-mix output.
- Instant Voice Cloning (Beta): creates a reusable voice from a clean 10–15-second single-speaker reference clip; supports cross-lingual synthesis.
- Bulbul v4 Flash: alternative standard TTS with 200+ persona voices in 11 languages.
- Mayura: optional translation layer; avoid translating canonical entities unless a specific flow requires it.
- Sarvam 105B Conversations: optional Indic dialogue reasoning backend.

## Current limitations and next steps

- Current UI is push-to-talk, not continuous duplex streaming.
- REST ASR is limited to 30 seconds per clip; longer recordings need chunking or batch transcription.
- Add Realtime Saaras streaming and WebSocket cloned-voice generation for lower latency.
- Persist voice IDs in deployment secrets rather than relying on Streamlit session state.
- Add multilingual end-to-end tests with entity-preservation assertions before claiming reliable booking in every supported language.

## Initial language test matrix

| Language / style | Input example | Critical entities to preserve |
|---|---|---|
| Bengali | কলকাতায় পার্ক স্ট্রিটে বাংলা খাবার খুঁজুন | Kolkata, Park Street, Bengali cuisine |
| Hindi + English | कल 7 pm पर 4 लोगों के लिए table book करना है | tomorrow, 19:00, party size 4 |
| Hinglish | Koramangala mein 8 baje 5 log ke liye table chahiye | Koramangala, 20:00, party size 5 |
| Tamil + English | நாளைக்கு 7 pm 2 பேருக்கு table வேண்டும் | tomorrow, 19:00, party size 2 |
| Romanized Bengali | kal Park Street e 6 jon er jonno table chai | Park Street, tomorrow, party size 6 |

The matrix is a test plan, not a claim that all listed language flows have been live-validated.
