from elevenlabs.client import ElevenLabs

API_KEY = "sk_a7a79d8ec21ee62f1c0874caaed4576c0cb470adf2b708fa"
client = ElevenLabs(api_key=API_KEY)

print("Client attributes:", dir(client))
try:
    print("Does client.text_to_speech exist?", client.text_to_speech)
    print("Attributes:", dir(client.text_to_speech))
except:
    print("client.text_to_speech does not exist")
