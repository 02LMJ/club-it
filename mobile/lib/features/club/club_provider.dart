import 'package:flutter/foundation.dart';

import '../../core/network/api_exception.dart';
import '../../data/models/club.dart';
import '../../data/models/post.dart';
import '../../data/repositories/club_repository.dart';

/// 동아리 목록, 검색어, 즐겨찾기 상태 관리.
/// 홈 탭과 즐겨찾기 탭이 같은 객체를 보기 때문에
/// 한쪽에서 별을 누르면 다른 탭에도 바로 반영된다.
class ClubProvider extends ChangeNotifier {
  ClubProvider(this._repository);

  final ClubRepository _repository;

  List<Club> _clubs = [];
  final Set<int> _favoriteIds = {};

  /// 즐겨찾기 중 새 글 알림을 끈 동아리 (즐겨찾기하면 기본은 알림 켜짐)
  final Set<int> _mutedIds = {};
  String _keyword = '';
  String? _selectedCategory; // null이면 '전체'
  bool _recruitingOnly = false;
  bool _isLoading = false;
  String? _errorMessage;

  bool get isLoading => _isLoading;
  String? get errorMessage => _errorMessage;
  String get keyword => _keyword;
  String? get selectedCategory => _selectedCategory;
  bool get recruitingOnly => _recruitingOnly;

  /// 칩으로 보여줄 카테고리 목록 (불러온 동아리에 있는 것만, 정해진 순서대로)
  List<String> get categories {
    const order = ['학술', '봉사', '예술', '체육', '종교', '취미', '기타'];
    final existing = _clubs.map((c) => c.category).toSet();
    return [
      ...order.where(existing.contains),
      ...existing.where((c) => !order.contains(c)),
    ];
  }

  /// 검색어 + 카테고리 + 모집 중 필터가 모두 적용된 동아리 목록
  /// 검색어 + 카테고리 + 모집 중 필터가 모두 적용된 동아리 목록
  /// 검색어가 있으면 정확도순: 이름이 검색어로 시작 > 이름에 포함 > 분야 > 소개
  List<Club> get filteredClubs {
    final keyword = _keyword.trim().toLowerCase();

    final filtered = _clubs.where((club) {
      if (_selectedCategory != null && club.category != _selectedCategory) {
        return false;
      }
      if (_recruitingOnly && !club.isRecruiting) return false;
      return keyword.isEmpty || _matchRank(club, keyword) < 4;
    }).toList();

    if (keyword.isEmpty) return filtered;

    // 같은 순위끼리는 원래 순서 유지
    final order = {for (var i = 0; i < filtered.length; i++) filtered[i]: i};
    filtered.sort((a, b) {
      final byRank =
          _matchRank(a, keyword).compareTo(_matchRank(b, keyword));
      return byRank != 0 ? byRank : order[a]!.compareTo(order[b]!);
    });
    return filtered;
  }

  /// 검색 정확도 (작을수록 위): 0 이름 시작, 1 이름 포함, 2 분야, 3 소개, 4 없음
  int _matchRank(Club club, String keyword) {
    final name = club.name.toLowerCase();
    if (name.startsWith(keyword)) return 0;
    if (name.contains(keyword)) return 1;
    if (club.category.toLowerCase().contains(keyword)) return 2;
    if (club.description.toLowerCase().contains(keyword)) return 3;
    return 4;
  }

  List<Club> get favoriteClubs =>
      _clubs.where((club) => _favoriteIds.contains(club.id)).toList();

  Club? findById(int id) {
    for (final club in _clubs) {
      if (club.id == id) return club;
    }
    return null;
  }

  bool isFavorite(int clubId) => _favoriteIds.contains(clubId);

  /// 즐겨찾기한 동아리의 새 글 알림이 켜져 있는지
  bool isNotifyOn(int clubId) =>
      _favoriteIds.contains(clubId) && !_mutedIds.contains(clubId);

  Future<void> loadClubs() async {
    _isLoading = true;
    _errorMessage = null;
    notifyListeners();
    try {
      _clubs = await _repository.fetchClubs();
      // 서버가 알려준 즐겨찾기 상태로 초기화
      _favoriteIds
        ..clear()
        ..addAll(_clubs.where((c) => c.isFavorite).map((c) => c.id));
      await _loadMuted();
    } on ApiException catch (e) {
      _errorMessage = e.message;
    } catch (_) {
      _errorMessage = '동아리 목록을 불러오지 못했습니다.';
    } finally {
      _isLoading = false;
      notifyListeners();
    }
  }

  /// 알림 끈 즐겨찾기 불러오기. 실패해도 목록은 보여줌 (모두 켜진 것으로 표시)
  Future<void> _loadMuted() async {
    try {
      final muted = await _repository.fetchMutedFavorites();
      _mutedIds
        ..clear()
        ..addAll(muted);
    } catch (_) {
      _mutedIds.clear();
    }
  }

  /// 새 글 알림 켜기/끄기. 화면에 먼저 반영하고, 서버 저장에 실패하면 되돌리고 다시 던짐
  Future<void> toggleNotify(int clubId) async {
    final wasOn = isNotifyOn(clubId);
    wasOn ? _mutedIds.add(clubId) : _mutedIds.remove(clubId);
    notifyListeners();
    try {
      await _repository.setFavoriteNotify(clubId, !wasOn);
    } catch (_) {
      wasOn ? _mutedIds.remove(clubId) : _mutedIds.add(clubId);
      notifyListeners();
      rethrow;
    }
  }

  void updateKeyword(String value) {
    _keyword = value;
    notifyListeners();
  }

  /// null을 넘기면 '전체'
  void selectCategory(String? category) {
    _selectedCategory = category;
    notifyListeners();
  }

  void setRecruitingOnly(bool value) {
    _recruitingOnly = value;
    notifyListeners();
  }

  /// 상세 화면용: 서버에서 최신 정보를 받아 목록에도 반영 (멤버 수·가입 상태 등)
  Future<Club> fetchClubDetail(int clubId) async {
    final club = await _repository.fetchClub(clubId);
    final index = _clubs.indexWhere((c) => c.id == clubId);
    if (index != -1) {
      final updated = [..._clubs];
      updated[index] = club;
      _clubs = updated;
    }
    club.isFavorite ? _favoriteIds.add(clubId) : _favoriteIds.remove(clubId);
    notifyListeners();
    return club;
  }

  Future<List<Post>> fetchPosts(int clubId) => _repository.fetchPosts(clubId);

  /// 가입 신청 후 최신 상태(PENDING)로 다시 조회. 실패하면 [ApiException]
  Future<Club> applyJoin(int clubId, {String? message}) async {
    final trimmed = message?.trim();
    await _repository.applyJoin(
      clubId,
      message: (trimmed == null || trimmed.isEmpty) ? null : trimmed,
    );
    return fetchClubDetail(clubId);
  }

  /// 신청 취소 후 최신 상태(CANCELED)로 다시 조회. 실패하면 [ApiException]
  Future<Club> cancelJoin(int clubId) async {
    await _repository.cancelJoin(clubId);
    return fetchClubDetail(clubId);
  }

  /// 동아리 탈퇴 후 최신 상세를 돌려줌 (멤버 수가 바뀌니 목록도 새로고침)
  Future<Club> leaveClub(int clubId) async {
    await _repository.leaveClub(clubId);
    loadClubs();
    return fetchClubDetail(clubId);
  }

  /// 별을 누르면 화면에 먼저 반영하고 서버에 저장.
  /// 서버 저장에 실패하면 원래대로 되돌리고 [ApiException]을 던진다.
  Future<void> toggleFavorite(int clubId) async {
    final wasFavorite = _favoriteIds.contains(clubId);
    _setFavorite(clubId, !wasFavorite);
    try {
      if (wasFavorite) {
        await _repository.removeFavorite(clubId);
      } else {
        await _repository.addFavorite(clubId);
      }
    } on ApiException catch (e) {
      // 409(이미 추가됨)·404(이미 해제됨)는 서버와 화면이 같은 상태라 그대로 둠
      if (e.statusCode == 409 || e.statusCode == 404) return;
      _setFavorite(clubId, wasFavorite);
      rethrow;
    } catch (_) {
      _setFavorite(clubId, wasFavorite);
      rethrow;
    }
  }

  void _setFavorite(int clubId, bool value) {
    value ? _favoriteIds.add(clubId) : _favoriteIds.remove(clubId);
    _mutedIds.remove(clubId); // 새로 즐겨찾기하면 서버도 알림 켜짐으로 시작
    notifyListeners();
  }

  /// 로그아웃 시: 사용자별 정보(즐겨찾기 등) 비우기
  void clear() {
    _clubs = [];
    _favoriteIds.clear();
    _mutedIds.clear();
    _keyword = '';
    _selectedCategory = null;
    _recruitingOnly = false;
    _errorMessage = null;
    notifyListeners();
  }
}
