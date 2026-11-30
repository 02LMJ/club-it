import 'package:flutter_test/flutter_test.dart';

import 'package:mobile/data/models/club_application.dart';
import 'package:mobile/data/models/my_membership.dart';

/// 서버 응답(JSON) → 앱 모델 변환: 승인일·새 가입 상태(LEFT, REMOVED)
void main() {
  Map<String, dynamic> json({
    required String status,
    String? approvedAt,
    String? rejectReason,
  }) =>
      {
        'membership_id': 1,
        'user_id': 7,
        'user_name': '학생1',
        'user_email': 'student1@cbnu.ac.kr',
        'club_id': 3,
        'club_name': 'IPSE',
        'member_role': 'MEMBER',
        'status': status,
        'join_date': '2026-10-20T09:00:00',
        'approved_at': approvedAt,
        'message': null,
        'reject_reason': rejectReason,
      };

  test('가입일은 승인일을 쓰고, 승인일이 없으면 신청일을 쓴다', () {
    final approved = MyMembership.fromJson(
        json(status: 'APPROVED', approvedAt: '2026-11-02T15:30:00'));
    expect(approved.joinedDate, DateTime(2026, 11, 2, 15, 30));

    // 승인일 칸이 생기기 전 데이터
    final old = MyMembership.fromJson(json(status: 'APPROVED'));
    expect(old.approvedAt, isNull);
    expect(old.joinedDate, DateTime(2026, 10, 20, 9));

    final member = ClubApplication.fromJson(
        json(status: 'APPROVED', approvedAt: '2026-11-02T15:30:00'));
    expect(member.joinedDate, DateTime(2026, 11, 2, 15, 30));
  });

  test('탈퇴·내보내짐 상태를 한글로 보여준다', () {
    expect(MyMembership.fromJson(json(status: 'LEFT')).statusLabel, '탈퇴함');

    final removed = MyMembership.fromJson(
        json(status: 'REMOVED', rejectReason: '활동 불참'));
    expect(removed.statusLabel, '내보내짐');
    expect(removed.rejectReason, '활동 불참');
  });
}
