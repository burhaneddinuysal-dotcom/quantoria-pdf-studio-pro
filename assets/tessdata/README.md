# Local OCR language models

Source: https://github.com/tesseract-ocr/tessdata_fast/tree/4.1.0

- eng.traineddata — English
- tur.traineddata — Turkish

These are official Tesseract fast LSTM models, downloaded from the pinned 4.1.0 tag. Model use is local; documents are not uploaded. See [LICENSE](LICENSE) for Apache-2.0 terms.

On Windows, the application temporarily copies the selected models to an ASCII-compatible temporary path when the installation path contains non-ASCII characters. The temporary copy is removed when OCR completes, fails or is cancelled.
