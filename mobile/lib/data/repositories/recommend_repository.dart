import '../../core/network/api_client.dart';
import '../../core/network/api_exception.dart';
import '../mock/mock_clubs.dart';
import '../models/recommendation.dart';

/// AI 동아리 추천 요청 (GET /ai/recommend/status, POST /ai/recommend)
abstract class RecommendRepository {
  /// 사용 가능 여부·오늘 남은 횟수
  Future<RecommendStatus> fetchStatus();

  /// [query] 자유 입력, [categories]·[mood]·[recruitingOnly]는 선택 조건
  Future<RecommendResult> recommend({
    required String query,
    List<String> categories = const [],
    RecommendMood? mood,
    bool recruitingOnly = false,
  });
}

/// 실제 서버(FastAPI)와 통신하는 구현
class ApiRecommendRepository implements RecommendRepository {
  ApiRecommendRepository(this._api);

  final ApiClient _api;

  @override
  Future<RecommendStatus> fetchStatus() async {
    final data = await _api.get('/ai/recommend/status');
    return RecommendStatus.fromJson(data as Map<String, dynamic>);
  }

  @override
  Future<RecommendResult> recommend({
    required String query,
    List<String> categories = const [],
    RecommendMood? mood,
    bool recruitingOnly = false,
  }) async {
    final data = await _api.post('/ai/recommend', body: {
      'query': query,
      'categories': categories,
      if (mood != null) 'mood': mood.value,
      'recruiting_only': recruitingOnly,
    });
    return RecommendResult.fromJson(data as Map<String, dynamic>);
  }
}

/// 서버 없이 화면을 개발·테스트할 때 쓰는 가짜 구현
/// 가짜 동아리 소개·공개 게시물에서 키워드로 찾아 최대 3개를 돌려줌 (LLM 없음)
class MockRecommendRepository implements RecommendRepository {
  MockRecommendRepository({this.dailyLimit = 5, this.enabled = true})
      : _remaining = dailyLimit;

  final int dailyLimit;

  /// false면 서버에서 AI를 끈 것처럼 ('준비 중' 화면 확인용)
  final bool enabled;
  int _remaining;

  /// 입력 단어 → 소개·게시물에서 찾을 말
  static const _synonyms = {
    '운동': ['체육', '축구', '훈련'],
    '축구': ['축구'],
    '스포츠': ['체육'],
    '음악': ['밴드', '공연'],
    '밴드': ['밴드', '공연'],
    '노래': ['밴드', '공연'],
    '공연': ['공연'],
    '개발': ['개발', '프로그래밍', '알고리즘'],
    '코딩': ['개발', '프로그래밍', '알고리즘'],
    '프로그래밍': ['프로그래밍'],
    '보안': ['보안', '해킹'],
    '해킹': ['해킹', '보안'],
    '봉사': ['봉사'],
    '별': ['천문', '관측'],
    '천문': ['천문', '관측'],
    '사진': ['사진'],
    '대회': ['대회', '리그', 'CTF'],
  };

  static const _moodTerms = {
    RecommendMood.friendly: ['누구나', '함께'],
    RecommendMood.growth: ['스터디', '훈련'],
    RecommendMood.achievement: ['대회', '리그', 'CTF'],
  };

  @override
  Future<RecommendStatus> fetchStatus() async => RecommendStatus(
        enabled: enabled,
        dailyLimit: dailyLimit,
        remainingToday: _remaining,
      );

  @override
  Future<RecommendResult> recommend({
    required String query,
    List<String> categories = const [],
    RecommendMood? mood,
    bool recruitingOnly = false,
  }) async {
    if (_remaining <= 0) {
      throw ApiException(
        statusCode: 429,
        message: '오늘 추천 횟수($dailyLimit회)를 모두 썼습니다. 내일 다시 이용해 주세요.',
      );
    }

    final terms = <String>{
      for (final entry in _synonyms.entries)
        if (query.contains(entry.key)) ...entry.value,
      if (mood != null) ..._moodTerms[mood]!,
    };

    final scored = <(int, RecommendItem)>[];
    for (final club in mockClubs) {
      if (recruitingOnly && !club.isRecruiting) continue;

      var score = categories.contains(club.category) ? 2 : 0;
      final evidence = <RecommendEvidence>[];

      if (terms.any(club.description.contains)) {
        score += 2;
        evidence.add(RecommendEvidence(
          type: 'club',
          title: '소개글',
          snippet: _cut(club.description),
        ));
      }
      // 부원 전용 게시물은 검색 대상에서 뺌
      for (final post in mockPosts) {
        if (post.clubId != club.id || post.visibility != 'PUBLIC') continue;
        if (terms.any((t) => post.title.contains(t) || post.content.contains(t))) {
          score += 1;
          evidence.add(RecommendEvidence(
            type: 'post',
            postId: post.id,
            title: post.title,
            snippet: _cut(post.content),
          ));
        }
      }

      if (score == 0) continue;
      scored.add((
        score,
        RecommendItem(
          clubId: club.id,
          reason: '[예시 추천 이유] ${club.name}의 '
              '${evidence.any((e) => e.isPost) ? '소개와 게시물' : '소개'}에 '
              '입력하신 관심사와 맞는 내용이 있어요.',
          evidence: evidence,
        ),
      ));
    }
    // 점수 높은 순, 같으면 id 순
    scored.sort((a, b) => a.$1 != b.$1
        ? b.$1.compareTo(a.$1)
        : a.$2.clubId.compareTo(b.$2.clubId));

    return RecommendResult(
      items: scored.take(3).map((e) => e.$2).toList(),
      remainingToday: --_remaining,
      isMock: true,
    );
  }

  static String _cut(String text) =>
      text.length <= 40 ? text : '${text.substring(0, 40)}…';
}
