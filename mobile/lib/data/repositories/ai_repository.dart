import '../../core/network/api_client.dart';
import '../../core/network/api_exception.dart';

/// LLM 작성 보조 작업 종류 (서버 task 값)
enum AiTask {
  title('title', '제목 추천'),
  draft('draft', '초안 만들기'),
  improve('improve', '문장 다듬기'),
  summary('summary', '요약하기');

  const AiTask(this.value, this.label);

  final String value;
  final String label;
}

/// AI 작성 보조를 쓸 수 있는지 (서버 GET /ai/status)
class AiStatus {
  const AiStatus({
    required this.enabled,
    required this.allowed,
    required this.dailyLimit,
    required this.remainingToday,
  });

  /// 서버에서 AI 기능을 켰는지
  final bool enabled;

  /// 이 사용자가 쓸 수 있는지 (동아리 임원·관리자만)
  final bool allowed;
  final int dailyLimit;
  final int remainingToday;

  /// AI 도우미 칸을 보여줄지
  bool get visible => enabled && allowed;

  factory AiStatus.fromJson(Map<String, dynamic> json) {
    return AiStatus(
      enabled: json['enabled'] as bool? ?? false,
      allowed: json['allowed'] as bool? ?? false,
      dailyLimit: json['daily_limit'] as int? ?? 0,
      remainingToday: json['remaining_today'] as int? ?? 0,
    );
  }
}

/// LLM 작성 보조 결과
class AiResult {
  const AiResult({
    required this.text,
    this.suggestions = const [],
    this.provider = 'mock',
    this.remainingToday,
  });

  /// 본문 초안·다듬은 문장·요약 결과
  final String text;

  /// 제목 추천일 때 제목 후보 목록
  final List<String> suggestions;

  /// 서버가 쓴 LLM (mock이면 API 키 없이 돌려주는 예시 응답)
  final String provider;

  bool get isMock => provider == 'mock';

  /// 이번 호출 후 오늘 남은 횟수 (서버가 안 보내면 null)
  final int? remainingToday;

  factory AiResult.fromJson(Map<String, dynamic> json) {
    return AiResult(
      text: json['result'] as String? ?? '',
      suggestions: (json['suggestions'] as List? ?? const [])
          .map((e) => e as String)
          .where((e) => e.isNotEmpty)
          .toList(),
      provider: json['provider'] as String? ?? 'mock',
      remainingToday: json['remaining_today'] as int?,
    );
  }
}

/// LLM 작성 보조 요청 (GET /ai/status, POST /ai/assist)
abstract class AiRepository {
  /// 사용 가능 여부·오늘 남은 횟수
  Future<AiStatus> fetchStatus();

  /// [text] 초안: 키워드·메모 / 제목 추천·다듬기·요약: 대상 본문
  Future<AiResult> assist({
    required AiTask task,
    required String postType,
    required String text,
    int? clubId,
  });
}

/// 실제 서버(FastAPI)와 통신하는 구현
class ApiAiRepository implements AiRepository {
  ApiAiRepository(this._api);

  final ApiClient _api;

  @override
  Future<AiStatus> fetchStatus() async {
    final data = await _api.get('/ai/status');
    return AiStatus.fromJson(data as Map<String, dynamic>);
  }

  @override
  Future<AiResult> assist({
    required AiTask task,
    required String postType,
    required String text,
    int? clubId,
  }) async {
    final data = await _api.post('/ai/assist', body: {
      'task': task.value,
      'post_type': postType,
      'text': text,
      if (clubId != null) 'club_id': clubId,
    });
    return AiResult.fromJson(data as Map<String, dynamic>);
  }
}

/// 서버 없이 화면을 개발·테스트할 때 쓰는 가짜 구현
class MockAiRepository implements AiRepository {
  MockAiRepository({this.dailyLimit = 20, this.allowed = true})
      : _remaining = dailyLimit;

  final int dailyLimit;

  /// false면 임원이 아닌 사용자처럼 (AI 칸 숨김 확인용)
  final bool allowed;
  int _remaining;

  @override
  Future<AiStatus> fetchStatus() async => AiStatus(
        enabled: true,
        allowed: allowed,
        dailyLimit: dailyLimit,
        remainingToday: _remaining,
      );

  @override
  Future<AiResult> assist({
    required AiTask task,
    required String postType,
    required String text,
    int? clubId,
  }) async {
    if (_remaining <= 0) {
      throw ApiException(
        statusCode: 429,
        message: '오늘 AI 사용 횟수($dailyLimit회)를 모두 썼습니다. 내일 다시 이용해 주세요.',
      );
    }
    final remaining = --_remaining;
    return switch (task) {
      AiTask.title => AiResult(
          text: '',
          suggestions: const ['함께할 신입 부원을 모집합니다', '초보도 환영! 신입 모집 안내'],
          remainingToday: remaining,
        ),
      AiTask.draft => AiResult(
          text: '[예시 초안] 신입 부원을 모집합니다.', remainingToday: remaining),
      AiTask.improve =>
        AiResult(text: '[다듬은 글] $text', remainingToday: remaining),
      AiTask.summary => AiResult(
          text: '[예시 요약] 신입 부원 모집 안내입니다.', remainingToday: remaining),
    };
  }
}
