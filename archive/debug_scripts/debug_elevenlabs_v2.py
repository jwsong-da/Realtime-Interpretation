from elevenlabs.client import ElevenLabs
try:
    from elevenlabs import clone
    print("Succesfully imported clone from elevenlabs")
except ImportError:
    print("Could not import clone from elevenlabs")

API_KEY = "sk_a7a79d8ec21ee62f1c0874caaed4576c0cb470adf2b708fa"
client = ElevenLabs(api_key=API_KEY)

if hasattr(client, 'clone'):
    print("client.clone exists")
else:
    print("client.clone does NOT exist")

if hasattr(client.voices, 'add'):
    print("client.voices.add exists")
else:
    print("client.voices.add does NOT exist")
    
# Check IVC attributes
try:
    print("client.voices.ivc attributes:", dir(client.voices.ivc))
except:
    print("client.voices.ivc does not exist")
