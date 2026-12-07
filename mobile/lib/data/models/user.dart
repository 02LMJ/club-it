/// 로그인한 사용자 정보 (서버 GET /auth/me 응답)
class User {
  const User({
    required this.id,
    required this.email,
    required this.name,
    required this.role,
    this.studentNo,
    this.mustChangePassword = false,
  });

  final int id;
  final String email;
  final String name;

  /// STUDENT / OFFICER(동아리 등록 권한) / ADMIN
  final String role;

  /// 학번 (관리자 계정은 null)
  final String? studentNo;

  /// 관리자가 임시 비밀번호를 발급한 계정 → 새 비밀번호로 바꾸기 전에는 다른 화면으로 못 감
  final bool mustChangePassword;

  bool get isAdmin => role == 'ADMIN';

  /// 새 동아리를 등록할 수 있는지 (관리자가 OFFICER 권한을 준 사용자, 또는 관리자)
  bool get canCreateClub => role == 'OFFICER' || role == 'ADMIN';

  factory User.fromJson(Map<String, dynamic> json) {
    return User(
      id: json['user_id'] as int,
      email: json['email'] as String,
      name: json['name'] as String,
      role: json['role'] as String? ?? 'STUDENT',
      studentNo: json['student_no'] as String?,
      mustChangePassword: json['must_change_password'] as bool? ?? false,
    );
  }
}
