from deepgram import LiveOptions
import inspect

print("LiveOptions fields:")
try:
    fields = list(LiveOptions.__dataclass_fields__.keys())
    fields.sort()
    for f in fields:
        print(f)
except:
    print(dir(LiveOptions))

print("\n__init__ signature:")
try:
    print(inspect.signature(LiveOptions.__init__))
except:
    print("Could not get signature")
