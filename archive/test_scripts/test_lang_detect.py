"""Test Deepgram SDK v5 language detection capabilities"""
from deepgram import DeepgramClient
import os
from dotenv import load_dotenv

load_dotenv()

client = DeepgramClient()

# Test 1: connect without language parameter
print("=" * 70)
print("Test 1: Calling connect() without language parameter")
print("=" * 70)
try:
    ctx = client.listen.v1.connect(
        model="nova-2",
        smart_format=True,
        interim_results=True
    )
    print("✅ Connection created (no language param)")
    
    # Check if connection object has any language detection methods
    conn = ctx.__enter__()
    print(f"Connection type: {type(conn)}")
    print(f"Connection attributes: {[x for x in dir(conn) if not x.startswith('_')]}")
    ctx.__exit__(None, None, None)
except Exception as e:
    print(f"❌ Failed: {e}")

# Test 2: Try detect_language parameter
print("\n" + "=" * 70)
print("Test 2: Trying detect_language=True")
print("=" * 70)
try:
    ctx = client.listen.v1.connect(
        model="nova-2",
        detect_language=True,
        smart_format=True,
        interim_results=True
    )
    print("✅ Connection created with detect_language=True")
    ctx.__enter__()
    ctx.__exit__(None, None, None)
except Exception as e:
    print(f"❌ Failed: {e}")

# Test 3: Check listen.v2
print("\n" + "=" * 70)
print("Test 3: Checking listen.v2 capabilities")
print("=" * 70)
try:
    print(f"v2 available: {hasattr(client.listen, 'v2')}")
    if hasattr(client.listen, 'v2'):
        print(f"v2 methods: {[x for x in dir(client.listen.v2) if not x.startswith('_')]}")
except Exception as e:
    print(f"❌ Failed: {e}")
