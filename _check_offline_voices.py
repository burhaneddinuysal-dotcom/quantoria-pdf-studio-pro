import json
from PySide6.QtWidgets import QApplication
from PySide6.QtTextToSpeech import QTextToSpeech
app=QApplication([])
engine=QTextToSpeech()
targets={"fr":"French","es":"Spanish","zh":"Chinese","ja":"Japanese","pt":"Portuguese","ar":"Arabic"}
found={}
for locale in engine.availableLocales():
    code=locale.name().split("_")[0]
    if code in targets:
        engine.setLocale(locale)
        names=[voice.name() for voice in engine.availableVoices()]
        if names:
            found.setdefault(code,[]).append({"locale":locale.name(),"voices":names})
print(json.dumps({"engine":engine.engine(),"available":found,"missing":[code for code in targets if code not in found]},ensure_ascii=True),flush=True)
engine.stop()
