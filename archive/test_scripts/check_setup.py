"""
설정 검증 스크립트 - 실시간 통역 시스템 실행 전 체크
"""
import sys
import os

def check_python_version():
    """Python 버전 확인"""
    version = sys.version_info
    print(f"✓ Python 버전: {version.major}.{version.minor}.{version.micro}")
    if version.major < 3 or (version.major == 3 and version.minor < 9):
        print("  ⚠️  경고: Python 3.9 이상 권장")
        return False
    return True

def check_dependencies():
    """의존성 패키지 확인"""
    required = [
        ("deepgram", "Deepgram SDK"),
        ("torch", "PyTorch"),
        ("torchaudio", "torchaudio"),
        ("soundfile", "soundfile"),
        ("sounddevice", "sounddevice"),
        ("transformers", "transformers"),
        ("openai", "OpenAI API"),
    ]
    
    all_ok = True
    for module, name in required:
        try:
            __import__(module)
            print(f"✓ {name}: 설치됨")
        except ImportError:
            print(f"✗ {name}: 설치되지 않음")
            all_ok = False
    
    return all_ok

def check_qwen_tts():
    """Qwen3-TTS 모듈 확인"""
    try:
        from qwen_tts import Qwen3TTSModel
        print("✓ qwen_tts: 설치됨")
        return True
    except ImportError:
        print("✗ qwen_tts: 설치되지 않음")
        print("  → 설치 방법:")
        print("     cd c:\\Users\\jwsong\\itto-mvp\\qwen3_tts_test\\Qwen3-TTS")
        print("     pip install -e .")
        return False

def check_cuda():
    """CUDA 사용 가능 여부 확인"""
    try:
        import torch
        if torch.cuda.is_available():
            device_name = torch.cuda.get_device_name(0)
            print(f"✓ CUDA: 사용 가능 ({device_name})")
            print(f"  GPU 메모리: {torch.cuda.get_device_properties(0).total_memory / 1e9:.1f} GB")
            return True
        else:
            print("⚠️  CUDA: 사용 불가 (CPU 모드로 실행 - 매우 느림)")
            return False
    except:
        print("⚠️  CUDA: 확인 실패")
        return False

def check_audio_devices():
    """오디오 장치 확인"""
    try:
        import sounddevice as sd
        devices = sd.query_devices()
        
        print("\n📢 사용 가능한 오디오 장치:")
        for i, dev in enumerate(devices):
            marker = " (기본값)" if i == sd.default.device[0] else ""
            print(f"  {i}: {dev['name']}{marker}")
        
        return True
    except Exception as e:
        print(f"✗ 오디오 장치 확인 실패: {e}")
        return False

def check_reference_audio():
    """참조 음성 파일 존재 확인"""
    path = r"C:\Users\jwsong\itto-mvp\qwen3_tts_test\voices\my_voice.wav"
    if os.path.exists(path):
        size_kb = os.path.getsize(path) / 1024
        print(f"✓ 참조 음성 파일: 존재 ({size_kb:.1f} KB)")
        return True
    else:
        print(f"✗ 참조 음성 파일: 없음 ({path})")
        print("  → 목소리 복제를 위해 참조 음성 파일이 필요합니다.")
        return False

def main():
    print("=" * 60)
    print("🔍 실시간 통역 시스템 설정 검증")
    print("=" * 60)
    print()
    
    results = []
    
    print("[1/6] Python 버전 확인")
    results.append(check_python_version())
    print()
    
    print("[2/6] 의존성 패키지 확인")
    results.append(check_dependencies())
    print()
    
    print("[3/6] Qwen3-TTS 모듈 확인")
    results.append(check_qwen_tts())
    print()
    
    print("[4/6] CUDA/GPU 확인")
    results.append(check_cuda())
    print()
    
    print("[5/6] 오디오 장치 확인")
    results.append(check_audio_devices())
    print()
    
    print("[6/6] 참조 음성 파일 확인")
    results.append(check_reference_audio())
    print()
    
    print("=" * 60)
    if all(results):
        print("✅ 모든 검증 통과! 시스템을 실행할 수 있습니다.")
        print("\n실행 방법:")
        print("  python run_realtime_interpretation.py")
    else:
        print("⚠️  일부 항목이 누락되었습니다. 위 내용을 확인하세요.")
        print("\n의존성 설치:")
        print("  pip install -r requirements.txt")
    print("=" * 60)

if __name__ == "__main__":
    main()
