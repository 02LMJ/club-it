import '../../core/network/api_client.dart';
import '../models/club.dart';
import '../models/club_application.dart';

/// 동아리 임원 전용: 가입 신청 관리, 부원 목록·내보내기·역할 변경, 동아리 등록·수정·삭제
abstract class ClubAdminRepository {
  /// 대기 중인 가입 신청 목록 (먼저 신청한 순)
  Future<List<ClubApplication>> fetchApplications(int clubId);

  /// 가입 신청 승인 / 거절(사유 포함). 처리 결과는 신청자에게 알림으로 감
  Future<void> decideApplication(
    int clubId,
    int membershipId, {
    required bool approve,
    String? rejectReason,
  });

  /// 승인된 부원 목록 (임원 먼저, 승인일 순)
  Future<List<ClubApplication>> fetchMembers(int clubId);

  /// 부원 내보내기. 사유는 본인에게 알림·내 동아리로 전달 (임원은 먼저 부원으로 바꿔야 함)
  Future<void> removeMember(int clubId, int membershipId, {String? reason});

  /// 부원 ↔ 임원 변경 (MEMBER / OFFICER). 마지막 임원은 부원으로 못 바꿈
  Future<void> changeMemberRole(int clubId, int membershipId, String role);

  /// 회장 위임 (회장만). 새 회장은 임원이 되고, 기존 회장은 부원이 됨
  Future<void> transferPresident(int clubId, int membershipId);

  /// 동아리 등록 (OFFICER 권한 사용자·관리자). 등록한 사람은 자동으로 그 동아리 임원
  Future<Club> createClub({
    required String name,
    required String category,
    required String description,
    required bool isRecruiting,
  });

  /// 동아리 정보·모집 여부 수정 (그 동아리 임원·관리자)
  Future<Club> updateClub(
    int clubId, {
    required String name,
    required String category,
    required String description,
    required bool isRecruiting,
  });

  /// 동아리 삭제 (목록에서 숨김 처리)
  Future<void> deleteClub(int clubId);
}

Map<String, dynamic> _clubBody(
  String name,
  String category,
  String description,
  bool isRecruiting,
) =>
    {
      'club_name': name,
      'category': category,
      'description': description,
      'recruit_status': isRecruiting,
    };

/// 실제 서버(FastAPI)와 통신하는 구현
class ApiClubAdminRepository implements ClubAdminRepository {
  ApiClubAdminRepository(this._api);

  final ApiClient _api;

  /// GET /clubs/{clubId}/applications?status=PENDING
  @override
  Future<List<ClubApplication>> fetchApplications(int clubId) async {
    final data = await _api.get(
      '/clubs/$clubId/applications',
      query: {'status': 'PENDING'},
    );
    return (data as List)
        .map((e) => ClubApplication.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  /// PATCH /clubs/{clubId}/applications/{membershipId}
  @override
  Future<void> decideApplication(
    int clubId,
    int membershipId, {
    required bool approve,
    String? rejectReason,
  }) async {
    await _api.patch('/clubs/$clubId/applications/$membershipId', body: {
      'status': approve ? 'APPROVED' : 'REJECTED',
      if (!approve) 'reject_reason': rejectReason,
    });
  }

  /// GET /clubs/{clubId}/members
  @override
  Future<List<ClubApplication>> fetchMembers(int clubId) async {
    final data = await _api.get('/clubs/$clubId/members');
    return (data as List)
        .map((e) => ClubApplication.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  /// POST /clubs/{clubId}/members/{membershipId}/remove
  @override
  Future<void> removeMember(int clubId, int membershipId,
      {String? reason}) async {
    await _api.post('/clubs/$clubId/members/$membershipId/remove',
        body: {'reason': reason});
  }

  /// POST /clubs/{clubId}/president
  @override
  Future<void> transferPresident(int clubId, int membershipId) async {
    await _api.post('/clubs/$clubId/president',
        body: {'membership_id': membershipId});
  }

  /// PATCH /clubs/{clubId}/members/{membershipId}/role
  @override
  Future<void> changeMemberRole(
      int clubId, int membershipId, String role) async {
    await _api.patch('/clubs/$clubId/members/$membershipId/role',
        body: {'member_role': role});
  }

  /// POST /clubs
  @override
  Future<Club> createClub({
    required String name,
    required String category,
    required String description,
    required bool isRecruiting,
  }) async {
    final data = await _api.post('/clubs',
        body: _clubBody(name, category, description, isRecruiting));
    return Club.fromJson(data as Map<String, dynamic>);
  }

  /// PATCH /clubs/{clubId}
  @override
  Future<Club> updateClub(
    int clubId, {
    required String name,
    required String category,
    required String description,
    required bool isRecruiting,
  }) async {
    final data = await _api.patch('/clubs/$clubId',
        body: _clubBody(name, category, description, isRecruiting));
    return Club.fromJson(data as Map<String, dynamic>);
  }

  /// DELETE /clubs/{clubId}
  @override
  Future<void> deleteClub(int clubId) async {
    await _api.delete('/clubs/$clubId');
  }
}

/// 서버 없이 화면을 개발·테스트할 때 쓰는 가짜 구현
class MockClubAdminRepository implements ClubAdminRepository {
  final List<ClubApplication> _pending = [
    ClubApplication(
      id: 11,
      userId: 4,
      userName: '학생2',
      userEmail: 'student2@cbnu.ac.kr',
      status: 'PENDING',
      role: 'MEMBER',
      joinDate: DateTime(2026, 11, 25, 14, 0),
      message: '기타를 3년 쳤고 공연 무대에 서 보고 싶어요!',
    ),
    ClubApplication(
      id: 12,
      userId: 5,
      userName: '학생3',
      userEmail: 'student3@cbnu.ac.kr',
      status: 'PENDING',
      role: 'MEMBER',
      joinDate: DateTime(2026, 11, 26, 9, 30),
    ),
  ];

  @override
  Future<List<ClubApplication>> fetchApplications(int clubId) async =>
      List.of(_pending);

  @override
  Future<void> decideApplication(
    int clubId,
    int membershipId, {
    required bool approve,
    String? rejectReason,
  }) async {
    final i = _pending.indexWhere((a) => a.id == membershipId);
    if (i < 0) return;
    final a = _pending.removeAt(i);
    if (approve) {
      _members.add(ClubApplication(
        id: a.id,
        userId: a.userId,
        userName: a.userName,
        userEmail: a.userEmail,
        status: 'APPROVED',
        role: 'MEMBER',
        joinDate: a.joinDate,
        message: a.message,
      ));
    }
  }

  final List<ClubApplication> _members = [
    ClubApplication(
      id: 1,
      userId: 1,
      userName: '학생1',
      userEmail: 'student1@cbnu.ac.kr',
      status: 'APPROVED',
      role: 'OFFICER',
      joinDate: DateTime(2026, 3, 2, 10, 0),
      isPresident: true,
    ),
    ClubApplication(
      id: 5,
      userId: 6,
      userName: '김부원',
      userEmail: 'member1@cbnu.ac.kr',
      status: 'APPROVED',
      role: 'MEMBER',
      joinDate: DateTime(2026, 3, 10, 18, 0),
    ),
  ];

  @override
  Future<Club> createClub({
    required String name,
    required String category,
    required String description,
    required bool isRecruiting,
  }) async {
    return Club(
      id: 100,
      name: name,
      category: category,
      description: description,
      isRecruiting: isRecruiting,
      memberCount: 1,
      myStatus: 'APPROVED',
      myRole: 'OFFICER',
    );
  }

  @override
  Future<Club> updateClub(
    int clubId, {
    required String name,
    required String category,
    required String description,
    required bool isRecruiting,
  }) async {
    return Club(
      id: clubId,
      name: name,
      category: category,
      description: description,
      isRecruiting: isRecruiting,
      memberCount: _members.length,
      myStatus: 'APPROVED',
      myRole: 'OFFICER',
    );
  }

  @override
  Future<void> deleteClub(int clubId) async {}

  @override
  Future<void> removeMember(int clubId, int membershipId,
      {String? reason}) async {
    _members.removeWhere((m) => m.id == membershipId);
  }

  @override
  Future<void> changeMemberRole(
      int clubId, int membershipId, String role) async {
    final i = _members.indexWhere((m) => m.id == membershipId);
    _members[i] = _members[i].copyWith(role: role);
  }

  @override
  Future<void> transferPresident(int clubId, int membershipId) async {
    for (var i = 0; i < _members.length; i++) {
      final m = _members[i];
      if (m.id == membershipId) {
        _members[i] = m.copyWith(role: 'OFFICER', isPresident: true);
      } else if (m.isPresident) {
        _members[i] = m.copyWith(role: 'MEMBER', isPresident: false);
      }
    }
  }

  @override
  Future<List<ClubApplication>> fetchMembers(int clubId) async {
    final list = List.of(_members)
      ..sort((a, b) {
        if (a.isPresident != b.isPresident) return a.isPresident ? -1 : 1;
        if (a.role != b.role) return a.role == 'OFFICER' ? -1 : 1;
        return a.userName.compareTo(b.userName);
      });
    return list;
  }
}
