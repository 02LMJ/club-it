/// 내 가입 신청·가입 현황 한 건 (서버 GET /me/memberships 응답)
class MyMembership {
  const MyMembership({
    required this.id,
    required this.clubId,
    required this.clubName,
    required this.status,
    required this.role,
    required this.joinDate,
    this.approvedAt,
    this.message,
    this.rejectReason,
  });

  final int id;
  final int clubId;
  final String clubName;

  /// PENDING / APPROVED / REJECTED / CANCELED / LEFT(본인 탈퇴) / REMOVED(임원이 내보냄)
  final String status;

  /// MEMBER / OFFICER
  final String role;
  /// 가입 신청일
  final DateTime joinDate;

  /// 가입 승인일 (승인 전이면 null)
  final DateTime? approvedAt;
  final String? message;

  /// 거절 사유, 또는 내보낸 사유(REMOVED)
  final String? rejectReason;

  /// 가입일: 승인일, 예전 데이터라 승인일이 없으면 신청일
  DateTime get joinedDate => approvedAt ?? joinDate;

  String get statusLabel => switch (status) {
        'PENDING' => '승인 대기',
        'APPROVED' => role == 'OFFICER' ? '임원' : '가입 완료',
        'REJECTED' => '거절됨',
        'CANCELED' => '신청 취소',
        'LEFT' => '탈퇴함',
        'REMOVED' => '내보내짐',
        _ => status,
      };

  factory MyMembership.fromJson(Map<String, dynamic> json) {
    return MyMembership(
      id: json['membership_id'] as int,
      clubId: json['club_id'] as int,
      clubName: json['club_name'] as String? ?? '',
      status: json['status'] as String,
      role: json['member_role'] as String? ?? 'MEMBER',
      joinDate: DateTime.parse(json['join_date'] as String),
      approvedAt: json['approved_at'] == null
          ? null
          : DateTime.parse(json['approved_at'] as String),
      message: json['message'] as String?,
      rejectReason: json['reject_reason'] as String?,
    );
  }
}
