import 'package:flutter/material.dart';

import '../../core/theme/app_text_styles.dart';

/// 개인정보 수집·이용 안내 (가입 화면 '내용 보기', 마이페이지에서 사용)
/// ※ 베타 운영 전에 팀에서 내용(문의처, 보관 기간)을 확인하고 고칠 것
const privacyNoticeTitle = '개인정보 수집·이용 안내';

const privacyNoticeSections = <(String, String)>[
  (
    '수집하는 항목',
    '이름, 학번, 학교 이메일, 비밀번호(암호화해서 저장), '
        '동아리 가입 신청서에 적은 내용, 작성한 게시물·댓글',
  ),
  (
    '이용 목적',
    '회원 확인과 로그인, 동아리 가입 신청·승인, 게시물·알림 제공, 부정 이용 방지',
  ),
  (
    '다른 사람에게 보이는 정보',
    '가입을 신청한 동아리의 임원에게 이름·학번·이메일·신청서 내용이 보여요. '
        '게시물과 댓글에는 이름이 표시돼요.',
  ),
  (
    'AI 기능 이용 시',
    'AI 글쓰기 도우미와 동아리 추천에 입력한 글은 답변을 만들기 위해 '
        'Anthropic(미국)의 AI 서비스로 전송돼요. 전화번호 같은 개인정보는 입력하지 마세요. '
        '입력한 글은 Club-it 서버에 저장하지 않아요.',
  ),
  (
    '보관 기간',
    '회원 탈퇴 시 이름·이메일·학번·신청서 내용은 바로 지워요. '
        '작성한 게시물·댓글은 "(탈퇴한 사용자)"로 남아요.',
  ),
  (
    '동의를 거부할 권리',
    '동의하지 않을 수 있지만, 이 경우 회원가입을 할 수 없어요.',
  ),
];

Future<void> showPrivacyNotice(BuildContext context) {
  return showDialog<void>(
    context: context,
    builder: (context) => AlertDialog(
      title: const Text(privacyNoticeTitle),
      content: SingleChildScrollView(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          mainAxisSize: MainAxisSize.min,
          children: [
            for (final (title, body) in privacyNoticeSections) ...[
              Text(title, style: AppTextStyles.label),
              const SizedBox(height: 4),
              Text(body, style: AppTextStyles.bodySecondary),
              const SizedBox(height: 14),
            ],
          ],
        ),
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.of(context).pop(),
          child: const Text('확인'),
        ),
      ],
    ),
  );
}
