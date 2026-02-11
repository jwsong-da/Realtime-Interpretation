from elevenlabs.client import ElevenLabs

API_KEY = "sk_a7a79d8ec21ee62f1c0874caaed4576c0cb470adf2b708fa"
client = ElevenLabs(api_key=API_KEY)

print("Client attributes:", dir(client))
print("Voices attributes:", dir(client.voices))
try:
    print("Clone method:", client.clone)
except:
    print("No client.clone method")
