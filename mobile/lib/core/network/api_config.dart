import 'package:flutter/foundation.dart';

/// 서버 주소 설정 (docs/app-server-flow.md 공통 규칙)
///
/// - 웹·윈도우: http://localhost:8001
/// - 안드로이드 에뮬레이터: http://10.0.2.2:8001
/// - 실제 폰 등 다른 주소: flutter run --dart-define=API_BASE_URL=http://192.168.0.10:8001
/// - 배포(APK·웹) 빌드: 반드시 https 주소를 넣어서 빌드
///   flutter build apk --release --dart-define=API_BASE_URL=https://api.<도메인>
///   (빠뜨리면 [isMisconfigured] → 모든 요청이 '앱 설정 오류' 안내로 실패)
class ApiConfig {
  ApiConfig._();

  static const _override = String.fromEnvironment('API_BASE_URL');

  static String get baseUrl {
    if (_override.isNotEmpty) return _override;
    if (kIsWeb) return 'http://localhost:8001';
    if (defaultTargetPlatform == TargetPlatform.android) {
      return 'http://10.0.2.2:8001';
    }
    return 'http://localhost:8001';
  }

  static const timeout = Duration(seconds: 10);

  /// 배포 빌드인데 서버 주소를 넣지 않고 빌드한 경우 (localhost로는 사용자 폰에서 연결 불가)
  static bool get isMisconfigured => kReleaseMode && _override.isEmpty;
}
