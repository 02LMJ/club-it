/// 관리자 화면의 사용자 (서버 GET /admin/users 응답)
class AdminUser {
  const AdminUser({
    required this.id,
    required this.email,
    required this.name,
    required this.role,
    required this.createdAt,
    this.studentNo,
  });

  final int id;
  final String email;
  final String name;

  /// STUDENT / OFFICER(동아리 등록 권한) / ADMIN
  final String role;
  final DateTime createdAt;

  /// 학번 (관리자 계정은 null)
  final String? studentNo;

  /// 화면에 보여줄 권한 이름
  String get roleLabel => roleLabelOf(role);

  static String roleLabelOf(String role) => switch (role) {
        'OFFICER' => '등록 권한',
        'ADMIN' => '관리자',
        _ => '학생',
      };

  AdminUser copyWith({String? role}) => AdminUser(
        id: id,
        email: email,
        name: name,
        role: role ?? this.role,
        createdAt: createdAt,
        studentNo: studentNo,
      );

  factory AdminUser.fromJson(Map<String, dynamic> json) {
    return AdminUser(
      id: json['user_id'] as int,
      email: json['email'] as String,
      name: json['name'] as String,
      role: json['role'] as String,
      createdAt: DateTime.parse(json['created_at'] as String),
      studentNo: json['student_no'] as String?,
    );
  }
}

/// OFFICER 현황 한 명 (서버 GET /admin/officers 응답)
class OfficerSummary {
  const OfficerSummary({
    required this.userId,
    required this.name,
    required this.email,
    required this.clubNames,
  });

  final int userId;
  final String name;
  final String email;

  /// 이 사람이 임원인 동아리 이름들
  final List<String> clubNames;

  factory OfficerSummary.fromJson(Map<String, dynamic> json) {
    return OfficerSummary(
      userId: json['user_id'] as int,
      name: json['name'] as String,
      email: json['email'] as String,
      clubNames: (json['clubs'] as List? ?? const [])
          .map((c) => (c as Map<String, dynamic>)['club_name'] as String)
          .toList(),
    );
  }
}
