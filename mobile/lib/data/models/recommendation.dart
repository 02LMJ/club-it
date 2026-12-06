/// AI 동아리 추천(RAG) 관련 모델
/// 서버: GET /ai/recommend/status, POST /ai/recommend

/// 원하는 분위기 (서버 mood 값)
enum RecommendMood {
  friendly('FRIENDLY', '친목 위주'),
  growth('GROWTH', '실력 향상'),
  achievement('ACHIEVEMENT', '대회·성과');

  const RecommendMood(this.value, this.label);

  final String value;
  final String label;
}

/// 추천 기능을 쓸 수 있는지·오늘 남은 횟수 (모든 학생 사용 가능)
class RecommendStatus {
  const RecommendStatus({
    required this.enabled,
    required this.dailyLimit,
    required this.remainingToday,
  });

  /// 서버에서 AI 기능을 켰는지 (false면 '준비 중' 표시)
  final bool enabled;
  final int dailyLimit;
  final int remainingToday;

  factory RecommendStatus.fromJson(Map<String, dynamic> json) {
    return RecommendStatus(
      enabled: json['enabled'] as bool? ?? false,
      dailyLimit: json['daily_limit'] as int? ?? 0,
      remainingToday: json['remaining_today'] as int? ?? 0,
    );
  }
}

/// 추천 근거: 검색으로 찾은 동아리 소개글 또는 게시물의 한 부분
class RecommendEvidence {
  const RecommendEvidence({
    required this.type,
    required this.title,
    required this.snippet,
    this.postId,
  });

  /// 'club'(동아리 소개) 또는 'post'(게시물)
  final String type;
  final String title;
  final String snippet;

  /// type이 'post'일 때 게시물 id (누르면 게시물 상세로 이동)
  final int? postId;

  bool get isPost => type == 'post' && postId != null;

  factory RecommendEvidence.fromJson(Map<String, dynamic> json) {
    return RecommendEvidence(
      type: json['type'] as String? ?? 'club',
      title: json['title'] as String? ?? '',
      snippet: json['snippet'] as String? ?? '',
      postId: json['post_id'] as int?,
    );
  }
}

/// 추천된 동아리 1개. 이름·분야·모집 여부는 앱이 가진 동아리 목록에서 club_id로 찾음
class RecommendItem {
  const RecommendItem({
    required this.clubId,
    required this.reason,
    this.evidence = const [],
  });

  final int clubId;

  /// AI가 쓴 추천 이유 (1~2문장)
  final String reason;
  final List<RecommendEvidence> evidence;

  factory RecommendItem.fromJson(Map<String, dynamic> json) {
    return RecommendItem(
      clubId: json['club_id'] as int,
      reason: json['reason'] as String? ?? '',
      evidence: (json['evidence'] as List? ?? const [])
          .map((e) => RecommendEvidence.fromJson(e as Map<String, dynamic>))
          .toList(),
    );
  }
}

/// 추천 결과 (최대 3개, 비어 있으면 맞는 동아리 없음)
class RecommendResult {
  const RecommendResult({
    required this.items,
    this.remainingToday,
    this.isMock = false,
  });

  final List<RecommendItem> items;

  /// 이번 호출 후 오늘 남은 횟수 (서버가 안 보내면 null)
  final int? remainingToday;

  /// LLM 없이 만든 예시 결과인지 (서버 LLM_PROVIDER=mock)
  final bool isMock;

  factory RecommendResult.fromJson(Map<String, dynamic> json) {
    return RecommendResult(
      items: (json['items'] as List? ?? const [])
          .map((e) => RecommendItem.fromJson(e as Map<String, dynamic>))
          .toList(),
      remainingToday: json['remaining_today'] as int?,
      isMock: json['is_mock'] as bool? ?? false,
    );
  }
}
