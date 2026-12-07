# CP-11 — Indonesian Voice Studio

## Delivered
- Indonesian neural text-to-speech through the online Edge TTS service.
- Two selectable Indonesian voices: id-ID-GadisNeural and id-ID-ArdiNeural.
- Generate voice-over MP3 from pasted narration or a saved script.
- Generated MP3 is registered in the local Media Library and can be previewed/downloaded.
- API limits input to 12,000 characters.

## Requirements and limitations
- Backend requires internet access to the external TTS service.
- Voice generation is not offline and does not use the Gemini API key.
- Provider availability and voice output quality must be checked before production use.
- Generated voice files remain in local media storage.

## Verification
**PASS — CI VERIFIED**
- Tests mock the TTS provider and cover successful storage, short-text rejection, and provider failure.
- Backend tests and frontend production build passed in GitHub Actions runs 47857169521 and 47857326602; final dependency set includes edge-tts 7.4.2.
- Voice-over MP3 can be selected as the replacement audio track in Video Factory; the integrated render tests passed in the same run.
