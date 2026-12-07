import '../../core/network/api_client.dart';
import '../models/admin_user.dart';

/// 시스템 관리자 전용: 사용자 목록, 동아리 등록 권한(OFFICER) 지정·회수, OFFICER 현황
abstract class AdminRepository {
  /// [role]: STUDENT / OFFICER / ADMIN (null이면 전체), [query]: 이름·이메일 검색
  Future<List<AdminUser>> fetchUsers({String? role, String? query});

  /// OFFICER 지정 또는 STUDENT로 회수
  /// 회수해도 이미 임원인 동아리의 임원 권한은 그대로 유지됨 (새 동아리 등록 권한만 회수)
  Future<AdminUser> changeRole(int userId, String role);

  Future<List<OfficerSummary>> fetchOfficers();

  /// 임시 비밀번호 발급 → 응답에서 한 번만 받을 수 있는 임시 비밀번호(10자리)
  /// 사용자는 다음 로그인 때 반드시 새 비밀번호로 바꿔야 함. 관리자 계정은 400
  Future<String> issueTempPassword(int userId);
}

/// 실제 서버(FastAPI)와 통신하는 구현
class ApiAdminRepository implements AdminRepository {
  ApiAdminRepository(this._api);

  final ApiClient _api;

  /// GET /admin/users?role=&q=
  @override
  Future<List<AdminUser>> fetchUsers({String? role, String? query}) async {
    final data = await _api.get('/admin/users', query: {
      'limit': '200',
      if (role != null) 'role': role,
      if (query != null && query.trim().isNotEmpty) 'q': query.trim(),
    });
    return (data as List)
        .map((e) => AdminUser.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  /// PATCH /admin/users/{userId}/role
  @override
  Future<AdminUser> changeRole(int userId, String role) async {
    final data =
        await _api.patch('/admin/users/$userId/role', body: {'role': role});
    return AdminUser.fromJson(data as Map<String, dynamic>);
  }

  /// POST /admin/users/{userId}/temp-password
  @override
  Future<String> issueTempPassword(int userId) async {
    final data = await _api.post('/admin/users/$userId/temp-password');
    return (data as Map<String, dynamic>)['temp_password'] as String;
  }

  /// GET /admin/officers
  @override
  Future<List<OfficerSummary>> fetchOfficers() async {
    final data = await _api.get('/admin/officers');
    return (data as List)
        .map((e) => OfficerSummary.fromJson(e as Map<String, dynamic>))
        .toList();
  }
}

/// 서버 없이 화면을 개발·테스트할 때 쓰는 가짜 구현
class MockAdminRepository implements AdminRepository {
  final List<AdminUser> _users = [
    AdminUser(
      id: 1,
      email: 'admin@cbnu.ac.kr',
      name: '관리자',
      role: 'ADMIN',
      createdAt: DateTime(2026, 9, 1),
    ),
    AdminUser(
      id: 2,
      email: 'officer1@cbnu.ac.kr',
      name: '김임원',
      role: 'OFFICER',
      createdAt: DateTime(2026, 9, 1),
    ),
    AdminUser(
      id: 4,
      email: 'student1@cbnu.ac.kr',
      name: '박학생',
      role: 'STUDENT',
      createdAt: DateTime(2026, 9, 2),
    ),
    AdminUser(
      id: 5,
      email: 'student2@cbnu.ac.kr',
      name: '최학생',
      role: 'STUDENT',
      createdAt: DateTime(2026, 9, 2),
    ),
  ];

  @override
  Future<List<AdminUser>> fetchUsers({String? role, String? query}) async {
    final q = (query ?? '').trim();
    return _users
        .where((u) => role == null || u.role == role)
        .where((u) => q.isEmpty || u.name.contains(q) || u.email.contains(q))
        .toList();
  }

  @override
  Future<AdminUser> changeRole(int userId, String role) async {
    final i = _users.indexWhere((u) => u.id == userId);
    _users[i] = _users[i].copyWith(role: role);
    return _users[i];
  }

  @override
  Future<String> issueTempPassword(int userId) async => 'Tmp7kQ2xPa';

  @override
  Future<List<OfficerSummary>> fetchOfficers() async {
    return [
      for (final u in _users.where((u) => u.role == 'OFFICER'))
        OfficerSummary(
          userId: u.id,
          name: u.name,
          email: u.email,
          clubNames: u.id == 2 ? const ['CATS', 'COSMIC'] : const [],
        ),
    ];
  }
}
