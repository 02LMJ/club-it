/// 임원이 보는 가입 신청 한 건 (서버 GET /clubs/{id}/applications 응답)
/// 부원 목록(GET /clubs/{id}/members)도 같은 형식
class ClubApplication {
  const ClubApplication({
    required this.id,
    required this.userId,
    required this.userName,
    required this.userEmail,
    required this.status,
    required this.role,
    required this.joinDate,
    this.approvedAt,
    this.message,
    this.studentNo,
    this.isPresident = false,
  });

  /// membership_id (승인·거절할 때 사용)
  final int id;
  final int userId;
  final String userName;
  final String userEmail;

  /// 신청자 학번 (예전 계정이면 null)
  final String? studentNo;

  /// 목록에 보여줄 한 줄: '학번 · 이메일'
  String get contactLine =>
      studentNo == null ? userEmail : '$studentNo · $userEmail';

  /// PENDING / APPROVED / REJECTED / CANCELED
  final String status;

  /// MEMBER / OFFICER
  final String role;

  /// 신청한 날
  final DateTime joinDate;

  /// 가입 승인일 (승인 전이면 null)
  final DateTime? approvedAt;

  /// 가입일: 승인일, 예전 데이터라 승인일이 없으면 신청일
  DateTime get joinedDate => approvedAt ?? joinDate;

  /// 신청자가 쓴 지원 동기
  final String? message;

  /// 부원 목록에서 이 사람이 회장인지
  final bool isPresident;

  /// 역할·회장 여부만 바꾼 복사본 (가짜 데이터용)
  ClubApplication copyWith({String? role, bool? isPresident}) {
    return ClubApplication(
      id: id,
      userId: userId,
      userName: userName,
      userEmail: userEmail,
      status: status,
      role: role ?? this.role,
      joinDate: joinDate,
      approvedAt: approvedAt,
      message: message,
      studentNo: studentNo,
      isPresident: isPresident ?? this.isPresident,
    );
  }

  factory ClubApplication.fromJson(Map<String, dynamic> json) {
    return ClubApplication(
      id: json['membership_id'] as int,
      userId: json['user_id'] as int,
      userName: json['user_name'] as String? ?? '',
      userEmail: json['user_email'] as String? ?? '',
      studentNo: json['user_student_no'] as String?,
      status: json['status'] as String,
      role: json['member_role'] as String? ?? 'MEMBER',
      joinDate: DateTime.parse(json['join_date'] as String),
      approvedAt: json['approved_at'] == null
          ? null
          : DateTime.parse(json['approved_at'] as String),
      message: json['message'] as String?,
      isPresident: json['is_president'] as bool? ?? false,
    );
  }
}
