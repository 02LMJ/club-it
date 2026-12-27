import '../../core/network/api_client.dart';
import '../mock/mock_clubs.dart';
import '../models/club.dart';
import '../models/post.dart';

/// 동아리 데이터를 가져오는 방법을 정의한 인터페이스.
/// 화면(Provider)은 이 인터페이스만 알고, 실제 구현이 가짜 데이터인지
/// 서버 API인지는 main.dart에서 갈아끼운다.
abstract class ClubRepository {
  Future<List<Club>> fetchClubs();

  /// 동아리 상세 (내 가입 상태·역할 포함)
  Future<Club> fetchClub(int clubId);

  /// 동아리 게시물 목록 (최신순)
  Future<List<Post>> fetchPosts(int clubId);

  Future<void> addFavorite(int clubId);

  Future<void> removeFavorite(int clubId);

  /// 즐겨찾기 중 새 글 알림을 끈 동아리 id (GET /me/favorites 의 notify_enabled=false)
  Future<Set<int>> fetchMutedFavorites();

  /// 즐겨찾기한 동아리의 새 글 알림 켜기/끄기
  Future<void> setFavoriteNotify(int clubId, bool enabled);

  /// 가입 신청 (신청 메시지는 선택)
  Future<void> applyJoin(int clubId, {String? message});

  /// 대기 중인 가입 신청 취소
  Future<void> cancelJoin(int clubId);

  /// 동아리 탈퇴 (가입된 부원 본인). 마지막 남은 임원이면 서버가 409로 거절
  Future<void> leaveClub(int clubId);
}

/// 실제 서버(FastAPI)와 통신하는 구현
class ApiClubRepository implements ClubRepository {
  ApiClubRepository(this._api);

  final ApiClient _api;

  /// 로그인 토큰이 함께 가므로 응답에 is_favorite, my_status가 채워진다.
  /// 검색·필터는 받아온 목록에서 앱이 바로 처리 (타이핑할 때마다 요청하지 않도록)
  /// 서버는 한 번에 최대 100개씩 주므로, 덜 찬 페이지가 올 때까지 이어서 받는다
  /// (예전엔 100개에서 끊겨 101번째 동아리부터 안 보였음)
  @override
  Future<List<Club>> fetchClubs() async {
    final rows = await _fetchAllPages('/clubs', pageSize: 100, maxPages: 10);
    return rows.map((e) => Club.fromJson(e as Map<String, dynamic>)).toList();
  }

  /// skip/limit 페이지를 차례로 받아 이어 붙임. [maxPages]로 무한 반복 방지
  Future<List<dynamic>> _fetchAllPages(
    String path, {
    required int pageSize,
    required int maxPages,
  }) async {
    final all = <dynamic>[];
    for (var page = 0; page < maxPages; page++) {
      final data = await _api.get(path, query: {
        'limit': '$pageSize',
        'skip': '${page * pageSize}',
      });
      final rows = data as List;
      all.addAll(rows);
      if (rows.length < pageSize) break;
    }
    return all;
  }

  @override
  Future<Club> fetchClub(int clubId) async {
    final data = await _api.get('/clubs/$clubId');
    return Club.fromJson(data as Map<String, dynamic>);
  }

  @override
  Future<List<Post>> fetchPosts(int clubId) async {
    // 최신순 최대 300개 (100개씩 3번)
    final rows = await _fetchAllPages('/clubs/$clubId/posts',
        pageSize: 100, maxPages: 3);
    return rows.map((e) => Post.fromJson(e as Map<String, dynamic>)).toList();
  }

  @override
  Future<void> addFavorite(int clubId) async {
    await _api.post('/clubs/$clubId/favorite');
  }

  @override
  Future<void> removeFavorite(int clubId) async {
    await _api.delete('/clubs/$clubId/favorite');
  }

  @override
  Future<Set<int>> fetchMutedFavorites() async {
    final data = await _api.get('/me/favorites');
    return {
      for (final f in (data as List).cast<Map<String, dynamic>>())
        if (f['notify_enabled'] == false) f['club_id'] as int,
    };
  }

  @override
  Future<void> setFavoriteNotify(int clubId, bool enabled) async {
    await _api.patch('/clubs/$clubId/favorite',
        body: {'notify_enabled': enabled});
  }

  @override
  Future<void> applyJoin(int clubId, {String? message}) async {
    await _api.post('/clubs/$clubId/join', body: {'message': message});
  }

  @override
  Future<void> cancelJoin(int clubId) async {
    await _api.post('/clubs/$clubId/join/cancel');
  }

  @override
  Future<void> leaveClub(int clubId) async {
    await _api.post('/clubs/$clubId/leave');
  }
}

/// 서버 없이 화면을 개발·테스트할 때 쓰는 가짜 구현
class MockClubRepository implements ClubRepository {
  /// 가짜 가입 상태 (clubId → PENDING / CANCELED)
  final Map<int, String> _statuses = {};

  /// 가짜 즐겨찾기 (서버처럼 상세를 다시 불러와도 유지되도록)
  final Set<int> _favorites = {};

  /// 가짜 알림 끈 즐겨찾기
  final Set<int> _muted = {};

  @override
  Future<List<Club>> fetchClubs() async {
    // 네트워크 지연 흉내
    await Future<void>.delayed(const Duration(milliseconds: 300));
    return mockClubs;
  }

  @override
  Future<Club> fetchClub(int clubId) async {
    final club = mockClubs.firstWhere((c) => c.id == clubId);
    final status = _statuses[clubId];
    return club.copyWith(
      myStatus: status,
      // 탈퇴하면 임원 자격도 없어짐 (서버와 같게)
      myRole: status == 'LEFT' ? 'MEMBER' : null,
      isFavorite: _favorites.contains(clubId),
    );
  }

  @override
  Future<List<Post>> fetchPosts(int clubId) async {
    return mockPosts.where((p) => p.clubId == clubId).toList();
  }

  @override
  Future<void> addFavorite(int clubId) async {
    _favorites.add(clubId);
    _muted.remove(clubId); // 서버처럼 새로 즐겨찾기하면 알림 켜짐
  }

  @override
  Future<void> removeFavorite(int clubId) async {
    _favorites.remove(clubId);
    _muted.remove(clubId);
  }

  @override
  Future<Set<int>> fetchMutedFavorites() async => {..._muted};

  @override
  Future<void> setFavoriteNotify(int clubId, bool enabled) async {
    enabled ? _muted.remove(clubId) : _muted.add(clubId);
  }

  @override
  Future<void> applyJoin(int clubId, {String? message}) async {
    _statuses[clubId] = 'PENDING';
  }

  @override
  Future<void> cancelJoin(int clubId) async {
    _statuses[clubId] = 'CANCELED';
  }

  @override
  Future<void> leaveClub(int clubId) async {
    _statuses[clubId] = 'LEFT';
  }
}
