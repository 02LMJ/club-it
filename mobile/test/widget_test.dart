import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'package:mobile/app.dart';
import 'package:mobile/core/network/api_exception.dart';
import 'package:mobile/core/storage/token_storage.dart';
import 'package:mobile/data/models/user.dart';
import 'package:mobile/core/theme/app_theme.dart';
import 'package:mobile/data/repositories/admin_repository.dart';
import 'package:mobile/data/repositories/ai_repository.dart';
import 'package:mobile/data/repositories/auth_repository.dart';
import 'package:mobile/data/repositories/club_admin_repository.dart';
import 'package:mobile/data/repositories/club_repository.dart';
import 'package:mobile/data/repositories/membership_repository.dart';
import 'package:mobile/data/repositories/notification_repository.dart';
import 'package:mobile/data/repositories/post_repository.dart';
import 'package:mobile/data/repositories/recommend_repository.dart';
import 'package:mobile/features/admin/admin_screen.dart';
import 'package:mobile/features/auth/auth_provider.dart';
import 'package:mobile/features/post/widgets/ai_assist_panel.dart';
import 'package:mobile/features/club/club_provider.dart';
import 'package:mobile/features/mypage/membership_provider.dart';
import 'package:mobile/features/notification/notification_provider.dart';

/// 서버 없이 테스트하기 위한 가짜 로그인 저장소
class FakeAuthRepository implements AuthRepository {
  static const validEmail = 'student1@cbnu.ac.kr';
  static const validPassword = 'test1234';

  @override
  Future<String> login({required String email, required String password}) async {
    if (email == validEmail && password == validPassword) return 'fake-token';
    throw const ApiException(
      statusCode: 401,
      message: '이메일 또는 비밀번호가 올바르지 않아요.',
    );
  }

  @override
  Future<void> requestSignupCode(String email) async {}

  @override
  Future<void> signup({
    required String name,
    required String email,
    required String password,
    required String studentNo,
    String? code,
  }) async {
    if (studentNo == takenStudentNo) {
      throw const ApiException(statusCode: 409, message: '이미 가입된 학번이에요.');
    }
  }

  /// 이미 가입된 학번 (중복 가입 안내 확인용)
  static const takenStudentNo = '2024040001';

  @override
  Future<void> deleteAccount(String password) async {
    if (password != validPassword) {
      throw const ApiException(
          statusCode: 401, message: '비밀번호가 올바르지 않아요.');
    }
  }

  @override
  Future<String?> changePassword({
    required String currentPassword,
    required String newPassword,
  }) async {
    if (currentPassword != validPassword) {
      throw const ApiException(
          statusCode: 401, message: '현재 비밀번호가 올바르지 않아요.');
    }
    mustChange = false;
    return 'fake-token-2';
  }

  /// true면 임시 비밀번호로 로그인한 계정처럼 (비밀번호 변경 화면으로 강제 이동)
  bool mustChange = false;

  @override
  Future<User> fetchMe() async => User(
        id: 1,
        email: validEmail,
        name: '학생1',
        role: 'STUDENT',
        mustChangePassword: mustChange,
      );
}

Future<void> pumpApp(
  WidgetTester tester, {
  int recommendLimit = 5,
  FakeAuthRepository? auth,
}) async {
  await tester.pumpWidget(
    MultiProvider(
      providers: [
        ChangeNotifierProvider(
          create: (_) =>
              AuthProvider(auth ?? FakeAuthRepository(), TokenStorage()),
        ),
        ChangeNotifierProvider(
          create: (_) => ClubProvider(MockClubRepository())..loadClubs(),
        ),
        ChangeNotifierProvider(
          create: (_) => MembershipProvider(MockMembershipRepository()),
        ),
        ChangeNotifierProvider(
          create: (_) => NotificationProvider(MockNotificationRepository()),
        ),
        Provider<PostRepository>(create: (_) => MockPostRepository()),
        Provider<AiRepository>(create: (_) => MockAiRepository()),
        Provider<RecommendRepository>(
          create: (_) => MockRecommendRepository(dailyLimit: recommendLimit),
        ),
        Provider<ClubAdminRepository>(
          create: (_) => MockClubAdminRepository(),
        ),
        Provider<AdminRepository>(create: (_) => MockAdminRepository()),
      ],
      child: const ClubItApp(),
    ),
  );
  await tester.pump(const Duration(milliseconds: 500));
  await tester.pumpAndSettle();

  // 시작 화면 → 로그인 화면
  expect(find.text('우리 학교 동아리, 한 곳에서'), findsOneWidget);
  await tester.tap(find.widgetWithText(FilledButton, '로그인'));
  await tester.pumpAndSettle();
}

/// 로그인 화면 입력창: 0번 이메일, 1번 비밀번호
Finder loginField(int index) => find.byType(TextFormField).at(index);

void main() {
  setUp(() => SharedPreferences.setMockInitialValues({}));

  testWidgets('빈 값으로 로그인하면 검증 문구가 보인다', (tester) async {
    await pumpApp(tester);

    await tester.tap(find.widgetWithText(FilledButton, '로그인'));
    await tester.pumpAndSettle();

    expect(find.text('이메일을 입력해주세요.'), findsOneWidget);
    expect(find.text('비밀번호를 입력해주세요.'), findsOneWidget);
  });

  testWidgets('비밀번호가 틀리면 서버 오류 메시지가 보인다', (tester) async {
    await pumpApp(tester);

    await tester.enterText(loginField(0), FakeAuthRepository.validEmail);
    await tester.enterText(loginField(1), 'wrong-password');
    await tester.tap(find.widgetWithText(FilledButton, '로그인'));
    await tester.pumpAndSettle();

    expect(find.text('이메일 또는 비밀번호가 올바르지 않아요.'), findsOneWidget);
  });

  testWidgets('로그인에 성공하면 동아리 목록으로 이동한다', (tester) async {
    await pumpApp(tester);

    await tester.enterText(loginField(0), FakeAuthRepository.validEmail);
    await tester.enterText(
        loginField(1), FakeAuthRepository.validPassword);
    await tester.tap(find.widgetWithText(FilledButton, '로그인'));
    await tester.pumpAndSettle();

    expect(find.textContaining('어떤 동아리를'), findsOneWidget);
    expect(find.text('CATS'), findsOneWidget);
  });

  testWidgets('카테고리 칩과 모집 중만 필터가 동작한다', (tester) async {
    await pumpApp(tester);
    await tester.enterText(loginField(0), FakeAuthRepository.validEmail);
    await tester.enterText(
        loginField(1), FakeAuthRepository.validPassword);
    await tester.tap(find.widgetWithText(FilledButton, '로그인'));
    await tester.pumpAndSettle();

    expect(find.text('전체 동아리 6'), findsOneWidget);

    await tester.tap(find.widgetWithText(ChoiceChip, '봉사'));
    await tester.pumpAndSettle();
    expect(find.text('봉사 동아리 1'), findsOneWidget);
    expect(find.text('IPSE'), findsOneWidget);
    expect(find.text('CATS'), findsNothing);

    await tester.tap(find.widgetWithText(ChoiceChip, '전체'));
    await tester.tap(find.text('모집 중만'));
    await tester.pumpAndSettle();
    expect(find.text('전체 동아리 4'), findsOneWidget); // 모집 마감 2개 숨김
    expect(find.text('COSMIC'), findsNothing); // 모집 마감 동아리는 숨김
  });

  testWidgets('동아리 카드를 누르면 상세 화면(소개·게시판·가입 버튼)이 열린다',
      (tester) async {
    await pumpApp(tester);
    await tester.enterText(loginField(0), FakeAuthRepository.validEmail);
    await tester.enterText(
        loginField(1), FakeAuthRepository.validPassword);
    await tester.tap(find.widgetWithText(FilledButton, '로그인'));
    await tester.pumpAndSettle();

    await tester.tap(find.text('CATS'));
    await tester.pumpAndSettle();

    expect(find.text('동아리 소개'), findsOneWidget);
    expect(find.text('게시판 2'), findsOneWidget);
    expect(find.widgetWithText(FilledButton, '가입 신청하기'), findsOneWidget);

    await tester.tap(find.text('게시판 2'));
    await tester.pumpAndSettle();
    expect(find.text('이번 주 스터디 공지'), findsOneWidget);
  });

  testWidgets('가입 신청하면 대기 중이 되고, 신청 취소하면 다시 신청할 수 있다',
      (tester) async {
    await pumpApp(tester);
    await tester.enterText(loginField(0), FakeAuthRepository.validEmail);
    await tester.enterText(
        loginField(1), FakeAuthRepository.validPassword);
    await tester.tap(find.widgetWithText(FilledButton, '로그인'));
    await tester.pumpAndSettle();

    // 상세 → 가입 신청 화면
    await tester.tap(find.text('CATS'));
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(FilledButton, '가입 신청하기'));
    await tester.pumpAndSettle();
    expect(find.text('신청자 정보'), findsOneWidget);
    expect(find.text('학생1'), findsOneWidget); // 로그인 정보 자동 입력

    // 신청하기 → 확인 창 → 신청
    await tester.enterText(find.byType(TextFormField), '열심히 하겠어요!');
    await tester.tap(find.widgetWithText(FilledButton, '신청하기'));
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(TextButton, '신청'));
    await tester.pumpAndSettle();

    // 상세 화면으로 돌아와서 대기 중 + 신청 취소 버튼
    expect(find.textContaining('승인을 기다리고 있어요'), findsOneWidget);
    await tester.tap(find.widgetWithText(OutlinedButton, '신청 취소'));
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(TextButton, '신청 취소'));
    await tester.pumpAndSettle();

    expect(find.widgetWithText(FilledButton, '가입 신청하기'), findsOneWidget);
  });

  testWidgets('게시물 상세에서 댓글을 작성하고 삭제할 수 있다', (tester) async {
    await pumpApp(tester);
    await tester.enterText(loginField(0), FakeAuthRepository.validEmail);
    await tester.enterText(
        loginField(1), FakeAuthRepository.validPassword);
    await tester.tap(find.widgetWithText(FilledButton, '로그인'));
    await tester.pumpAndSettle();

    // 홈 → CATS 상세 → 게시판 탭 → 게시물
    await tester.tap(find.text('CATS'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('게시판 2'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('이번 주 스터디 공지'));
    await tester.pumpAndSettle();

    expect(find.text('댓글 1'), findsOneWidget);
    expect(find.text('이번 주는 그래프 문제를 풀어요.'), findsOneWidget);

    // 댓글 작성
    await tester.enterText(find.byType(TextField).last, '참석할게요!');
    await tester.tap(find.byTooltip('댓글 등록'));
    await tester.pumpAndSettle();
    expect(find.text('댓글 2'), findsOneWidget);
    expect(find.text('참석할게요!'), findsOneWidget);

    // 내 댓글 메뉴 → 삭제 → 확인
    await tester.tap(find.byTooltip('댓글 메뉴'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('삭제').last);
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(TextButton, '삭제'));
    await tester.pumpAndSettle();
    expect(find.text('댓글 1'), findsOneWidget);
    expect(find.text('참석할게요!'), findsNothing);
  });

  testWidgets('내 동아리 탭에서 가입 신청 현황과 거절 사유를 볼 수 있다', (tester) async {
    await pumpApp(tester);
    await tester.enterText(loginField(0), FakeAuthRepository.validEmail);
    await tester.enterText(
        loginField(1), FakeAuthRepository.validPassword);
    await tester.tap(find.widgetWithText(FilledButton, '로그인'));
    await tester.pumpAndSettle();

    await tester.tap(find.text('내 동아리'));
    await tester.pumpAndSettle();

    expect(find.text('가입 신청 현황 2'), findsOneWidget);
    expect(find.text('승인 대기'), findsOneWidget);
    expect(find.text('거절 사유: 이번 학기 모집 정원 마감'), findsOneWidget);
  });

  testWidgets('게시판에서 종류 칩으로 공지·모집·홍보만 골라 볼 수 있다', (tester) async {
    await pumpApp(tester);
    await tester.enterText(loginField(0), FakeAuthRepository.validEmail);
    await tester.enterText(
        loginField(1), FakeAuthRepository.validPassword);
    await tester.tap(find.widgetWithText(FilledButton, '로그인'));
    await tester.pumpAndSettle();

    await tester.tap(find.text('CATS'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('게시판 2'));
    await tester.pumpAndSettle();

    // 처음엔 전체: 공지 + 모집글
    expect(find.text('이번 주 스터디 공지'), findsOneWidget);
    expect(find.text('2026-2 신입 부원 모집'), findsOneWidget);

    // 모집만
    await tester.tap(find.widgetWithText(ChoiceChip, '모집'));
    await tester.pumpAndSettle();
    expect(find.text('2026-2 신입 부원 모집'), findsOneWidget);
    expect(find.text('이번 주 스터디 공지'), findsNothing);

    // 홍보글은 없음
    await tester.tap(find.widgetWithText(ChoiceChip, '홍보'));
    await tester.pumpAndSettle();
    expect(find.text('홍보 게시물이 없어요'), findsOneWidget);

    // 다시 전체
    await tester.tap(find.widgetWithText(ChoiceChip, '전체'));
    await tester.pumpAndSettle();
    expect(find.text('이번 주 스터디 공지'), findsOneWidget);
  });

  testWidgets('홈의 🔔에서 알림을 보고, 누르면 읽음 처리 후 게시물로 이동한다',
      (tester) async {
    await pumpApp(tester);
    await tester.enterText(loginField(0), FakeAuthRepository.validEmail);
    await tester.enterText(
        loginField(1), FakeAuthRepository.validPassword);
    await tester.tap(find.widgetWithText(FilledButton, '로그인'));
    await tester.pumpAndSettle();

    // 로그인 직후엔 아직 안 불러왔으니 배지 없음 → 탭을 옮기면 불러와서 홈 🔔에 배지 1
    await tester.tap(find.text('내 동아리'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('홈'));
    await tester.pumpAndSettle();
    expect(find.widgetWithText(Badge, '1'), findsOneWidget);

    await tester.tap(find.byTooltip('알림'));
    await tester.pumpAndSettle();

    // 목록: 새 게시물 알림(안 읽음) + 가입 승인 알림(읽음)
    expect(find.text('[CATS] 새 공지사항: 이번 주 스터디 공지'), findsOneWidget);
    expect(find.text('[IPSE] 가입 신청이 승인됐어요.'), findsOneWidget);
    expect(find.byKey(const ValueKey('unread-dot')), findsOneWidget);

    // 게시물 알림을 누르면 게시물 상세로 이동
    await tester.tap(find.text('[CATS] 새 공지사항: 이번 주 스터디 공지'));
    await tester.pumpAndSettle();
    expect(find.text('이번 주 스터디 공지'), findsWidgets);

    // 돌아오면 읽음 처리되어 있음
    await tester.pageBack();
    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('unread-dot')), findsNothing);

    // 홈으로 돌아오면 다 읽었으니 배지도 사라짐
    await tester.pageBack();
    await tester.pumpAndSettle();
    expect(find.widgetWithText(Badge, '1'), findsNothing);
  });

  testWidgets('임원은 동아리 상세에서 글쓰기로 게시물을 등록할 수 있다', (tester) async {
    await pumpApp(tester);
    await tester.enterText(loginField(0), FakeAuthRepository.validEmail);
    await tester.enterText(
        loginField(1), FakeAuthRepository.validPassword);
    await tester.tap(find.widgetWithText(FilledButton, '로그인'));
    await tester.pumpAndSettle();

    // 임원이 아닌 동아리에는 글쓰기 버튼 없음
    await tester.tap(find.text('CATS'));
    await tester.pumpAndSettle();
    expect(find.text('글쓰기'), findsNothing);
    await tester.pageBack();
    await tester.pumpAndSettle();

    // 학생1이 임원인 울림 (검색해서 들어가기)
    await tester.enterText(find.byType(TextField).first, '울림');
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(Card, '울림'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('글쓰기'));
    await tester.pumpAndSettle();
    expect(find.text('게시물 작성'), findsOneWidget);

    // 빈 값으로 등록하면 검증 문구
    await tester.tap(find.widgetWithText(TextButton, '등록'));
    await tester.pumpAndSettle();
    expect(find.text('제목을 입력해주세요.'), findsOneWidget);
    expect(find.text('내용을 입력해주세요.'), findsOneWidget);

    // 종류·제목·내용 입력 후 등록 → 상세 화면으로 돌아옴
    await tester.tap(find.widgetWithText(ChoiceChip, '홍보'));
    await tester.enterText(find.byType(TextFormField).at(0), '신입 환영 공연');
    await tester.enterText(find.byType(TextFormField).at(1), '모두 놀러 오세요!');
    await tester.tap(find.widgetWithText(TextButton, '등록'));
    await tester.pumpAndSettle();

    expect(find.text('게시물을 등록했어요.'), findsOneWidget);
    expect(find.text('게시물 작성'), findsNothing);
  });

  testWidgets('작성자는 게시물을 수정하고 삭제할 수 있다', (tester) async {
    await pumpApp(tester);
    await tester.enterText(loginField(0), FakeAuthRepository.validEmail);
    await tester.enterText(
        loginField(1), FakeAuthRepository.validPassword);
    await tester.tap(find.widgetWithText(FilledButton, '로그인'));
    await tester.pumpAndSettle();

    await tester.enterText(find.byType(TextField).first, '울림');
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(Card, '울림'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('게시판 1'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('울림 정기 공연 안내'));
    await tester.pumpAndSettle();

    // ⋮ → 수정 → 기존 내용이 채워진 수정 화면
    await tester.tap(find.byTooltip('게시물 메뉴'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('수정'));
    await tester.pumpAndSettle();
    expect(find.text('게시물 수정'), findsOneWidget);
    expect(find.text('울림 정기 공연 안내'), findsOneWidget);

    await tester.enterText(
        find.byType(TextFormField).at(0), '울림 정기 공연 안내 (장소 변경)');
    await tester.tap(find.widgetWithText(TextButton, '저장'));
    await tester.pumpAndSettle();
    expect(find.text('울림 정기 공연 안내 (장소 변경)'), findsOneWidget);

    // ⋮ → 삭제 → 확인 → 게시판으로 돌아옴
    await tester.tap(find.byTooltip('게시물 메뉴'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('삭제'));
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(TextButton, '삭제'));
    await tester.pumpAndSettle();

    expect(find.text('게시물을 삭제했어요.'), findsOneWidget);
    expect(find.byTooltip('게시물 메뉴'), findsNothing);
  });

  testWidgets('글쓰기 화면에서 AI로 제목을 추천받고 문장을 다듬을 수 있다', (tester) async {
    await pumpApp(tester);
    await tester.enterText(loginField(0), FakeAuthRepository.validEmail);
    await tester.enterText(
        loginField(1), FakeAuthRepository.validPassword);
    await tester.tap(find.widgetWithText(FilledButton, '로그인'));
    await tester.pumpAndSettle();

    await tester.enterText(find.byType(TextField).first, '울림');
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(Card, '울림'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('글쓰기'));
    await tester.pumpAndSettle();

    // 본문 없이 제목 추천 → 안내
    await tester.ensureVisible(find.text('제목 추천'));
    await tester.tap(find.text('제목 추천'));
    await tester.pumpAndSettle();
    expect(find.text('본문을 먼저 입력해주세요.'), findsOneWidget);

    // 본문 입력 → 제목 추천 → 후보를 누르면 제목에 들어감
    await tester.enterText(find.byType(TextFormField).at(1), '신입 모집해요');
    await tester.ensureVisible(find.text('제목 추천'));
    await tester.tap(find.text('제목 추천'));
    await tester.pumpAndSettle();
    expect(find.textContaining('예시 응답 모드'), findsOneWidget);
    await tester.tap(find.text('함께할 신입 부원을 모집해요'));
    await tester.pumpAndSettle();
    // 한 번 썼으니 남은 횟수 1 줄어듦
    expect(find.text('오늘 19/20회 남음'), findsOneWidget);
    expect(
      tester.widget<TextFormField>(find.byType(TextFormField).at(0))
          .controller!
          .text,
      '함께할 신입 부원을 모집해요',
    );

    // 문장 다듬기 → 결과 확인 → 본문 교체
    await tester.ensureVisible(find.text('문장 다듬기'));
    await tester.tap(find.text('문장 다듬기'));
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(FilledButton, '이 글로 바꾸기'));
    await tester.pumpAndSettle();
    expect(
      tester.widget<TextFormField>(find.byType(TextFormField).at(1))
          .controller!
          .text,
      '[다듬은 글] 신입 모집해요',
    );
  });

  testWidgets('임원은 가입 신청을 승인하고, 사유를 적어 거절할 수 있다', (tester) async {
    await pumpApp(tester);
    await tester.enterText(loginField(0), FakeAuthRepository.validEmail);
    await tester.enterText(
        loginField(1), FakeAuthRepository.validPassword);
    await tester.tap(find.widgetWithText(FilledButton, '로그인'));
    await tester.pumpAndSettle();

    // 학생1이 임원인 울림 → 하단 [가입 신청 관리]
    await tester.enterText(find.byType(TextField).first, '울림');
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(Card, '울림'));
    await tester.pumpAndSettle();
    // 하단 버튼에 대기 중인 신청 수 표시
    await tester.tap(find.text('가입 신청 관리 (2)'));
    await tester.pumpAndSettle();

    expect(find.text('대기 중인 신청 2'), findsOneWidget);
    expect(find.text('기타를 3년 쳤고 공연 무대에 서 보고 싶어요!'), findsOneWidget);

    // 학생2 승인
    await tester.tap(find.widgetWithText(FilledButton, '승인').first);
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(TextButton, '승인'));
    await tester.pumpAndSettle();
    expect(find.text('학생2님의 가입을 승인했어요.'), findsOneWidget);
    expect(find.text('대기 중인 신청 1'), findsOneWidget);

    // 학생3 거절: 사유 없이 누르면 안내 → 사유 입력 후 거절
    await tester.tap(find.widgetWithText(OutlinedButton, '거절'));
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(FilledButton, '거절하기'));
    await tester.pumpAndSettle();
    expect(find.text('거절 사유를 입력해주세요.'), findsOneWidget);

    await tester.enterText(
        find.widgetWithText(TextField, '거절 사유를 입력해주세요.'),
        '이번 학기 모집 정원이 마감됐어요.');
    await tester.tap(find.widgetWithText(FilledButton, '거절하기'));
    await tester.pumpAndSettle();

    expect(find.text('학생3님의 신청을 거절했어요.'), findsOneWidget);
    expect(find.text('대기 중인 가입 신청이 없어요'), findsOneWidget);

    // 상세로 돌아오면 숫자가 사라짐
    await tester.pageBack();
    await tester.pumpAndSettle();
    expect(find.text('가입 신청 관리'), findsOneWidget);
  });

  testWidgets('임원은 부원 목록을 볼 수 있고, 승인한 신청자가 부원에 추가된다',
      (tester) async {
    await pumpApp(tester);
    await tester.enterText(loginField(0), FakeAuthRepository.validEmail);
    await tester.enterText(
        loginField(1), FakeAuthRepository.validPassword);
    await tester.tap(find.widgetWithText(FilledButton, '로그인'));
    await tester.pumpAndSettle();

    // 임원이 아닌 CATS에는 부원 목록 버튼 없음
    await tester.tap(find.text('CATS'));
    await tester.pumpAndSettle();
    expect(find.byTooltip('부원 목록'), findsNothing);
    await tester.pageBack();
    await tester.pumpAndSettle();

    await tester.enterText(find.byType(TextField).first, '울림');
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(Card, '울림'));
    await tester.pumpAndSettle();

    // 부원 목록: 임원 먼저
    await tester.tap(find.byTooltip('부원 목록'));
    await tester.pumpAndSettle();
    expect(find.text('부원 2명 · 임원 1명'), findsOneWidget);
    expect(find.text('학생1'), findsOneWidget);
    expect(find.text('김부원'), findsOneWidget);
    await tester.pageBack();
    await tester.pumpAndSettle();

    // 학생2 승인 후 다시 보면 3명
    await tester.tap(find.text('가입 신청 관리 (2)'));
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(FilledButton, '승인').first);
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(TextButton, '승인'));
    await tester.pumpAndSettle();
    await tester.pageBack();
    await tester.pumpAndSettle();

    await tester.tap(find.byTooltip('부원 목록'));
    await tester.pumpAndSettle();
    expect(find.text('부원 3명 · 임원 1명'), findsOneWidget);
    expect(find.text('학생2'), findsOneWidget);
  });

  testWidgets('임원은 동아리 정보를 수정할 수 있고, 삭제 버튼은 보이지 않는다', (tester) async {
    await pumpApp(tester);
    await tester.enterText(loginField(0), FakeAuthRepository.validEmail);
    await tester.enterText(
        loginField(1), FakeAuthRepository.validPassword);
    await tester.tap(find.widgetWithText(FilledButton, '로그인'));
    await tester.pumpAndSettle();

    // 일반 학생 계정에는 홈의 [＋ 동아리 등록] 없음
    expect(find.byTooltip('동아리 등록'), findsNothing);

    await tester.enterText(find.byType(TextField).first, '울림');
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(Card, '울림'));
    await tester.pumpAndSettle();

    // 수정 화면: 기존 정보가 채워져 있음 → 모집 끄고 저장
    await tester.tap(find.byTooltip('동아리 정보 수정'));
    await tester.pumpAndSettle();
    expect(find.text('동아리 정보 수정'), findsOneWidget);
    expect(
      tester.widget<TextFormField>(find.byType(TextFormField).at(0))
          .controller!
          .text,
      '울림',
    );
    await tester.ensureVisible(find.byType(SwitchListTile));
    await tester.tap(find.byType(SwitchListTile));
    await tester.pumpAndSettle();
    expect(find.textContaining('모집 기간이 아니에요'), findsOneWidget);
    await tester.tap(find.widgetWithText(TextButton, '저장'));
    await tester.pumpAndSettle();
    expect(find.text('동아리 정보를 수정했어요.'), findsOneWidget);

    // 다시 수정 화면: 관리자가 아니면 삭제 버튼 없음
    await tester.tap(find.byTooltip('동아리 정보 수정'));
    await tester.pumpAndSettle();
    expect(find.text('동아리 삭제'), findsNothing);
  });

  testWidgets('관리자는 사용자를 검색하고 동아리 등록 권한을 부여·회수할 수 있다',
      (tester) async {
    // 테스트 로그인 계정은 학생이라, 관리자 화면만 따로 띄워서 확인
    await tester.pumpWidget(
      Provider<AdminRepository>(
        create: (_) => MockAdminRepository(),
        child: MaterialApp(theme: AppTheme.light, home: const AdminScreen()),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('사용자 4명'), findsOneWidget);

    // 이름으로 검색
    await tester.enterText(find.byType(TextField), '최학생');
    await tester.testTextInput.receiveAction(TextInputAction.search);
    await tester.pumpAndSettle();
    expect(find.text('사용자 1명'), findsOneWidget);

    // 권한 부여 → 등록 권한 배지 + [권한 회수]
    await tester.tap(find.text('권한 부여'));
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(TextButton, '부여'));
    await tester.pumpAndSettle();
    expect(find.text('최학생님에게 동아리 등록 권한을 부여했어요.'), findsOneWidget);
    expect(find.text('권한 회수'), findsOneWidget);

    // 등록 권한 현황 탭에 나타남
    await tester.tap(find.text('등록 권한 현황'));
    await tester.pumpAndSettle();
    expect(find.text('최학생'), findsOneWidget);
    expect(find.text('CATS'), findsOneWidget); // 김임원의 동아리

    // 다시 사용자 탭에서 회수
    await tester.tap(find.text('사용자'));
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextField), '최학생');
    await tester.testTextInput.receiveAction(TextInputAction.search);
    await tester.pumpAndSettle();
    await tester.tap(find.text('권한 회수'));
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(TextButton, '회수'));
    await tester.pumpAndSettle();
    expect(find.text('권한 부여'), findsOneWidget);
  });

  testWidgets('별을 누르면 홈 위쪽 즐겨찾는 동아리에 나타나고, 끄면 사라진다',
      (tester) async {
    await pumpApp(tester);
    await tester.enterText(loginField(0), FakeAuthRepository.validEmail);
    await tester.enterText(
        loginField(1), FakeAuthRepository.validPassword);
    await tester.tap(find.widgetWithText(FilledButton, '로그인'));
    await tester.pumpAndSettle();

    // 처음엔 즐겨찾기가 없어서 섹션도 없음
    expect(find.textContaining('즐겨찾는 동아리'), findsNothing);

    // CATS 별 켜기
    await tester.tap(find.byTooltip('즐겨찾기').first);
    await tester.pumpAndSettle();
    expect(find.text('즐겨찾는 동아리 1'), findsOneWidget);
    expect(find.byKey(const ValueKey('favorite-1')), findsOneWidget);

    // 즐겨찾기 카드 → 상세 화면 → 상단 별 끄기 → 홈에서 섹션 사라짐
    await tester.tap(find.byKey(const ValueKey('favorite-1')));
    await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('즐겨찾기 해제'));
    await tester.pumpAndSettle();
    await tester.pageBack();
    await tester.pumpAndSettle();
    expect(find.textContaining('즐겨찾는 동아리'), findsNothing);
  });

  testWidgets('임원은 부원을 임원으로 지정·해제하고, 사유를 적어 내보낼 수 있다',
      (tester) async {
    await pumpApp(tester);
    await tester.enterText(loginField(0), FakeAuthRepository.validEmail);
    await tester.enterText(
        loginField(1), FakeAuthRepository.validPassword);
    await tester.tap(find.widgetWithText(FilledButton, '로그인'));
    await tester.pumpAndSettle();

    await tester.enterText(find.byType(TextField).first, '울림');
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(Card, '울림'));
    await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('부원 목록'));
    await tester.pumpAndSettle();
    expect(find.text('부원 2명 · 임원 1명'), findsOneWidget);
    // 본인(학생1)은 메뉴 없음 → 메뉴는 김부원 1개
    expect(find.byTooltip('부원 메뉴'), findsOneWidget);

    // 김부원 임원으로 지정
    await tester.tap(find.byTooltip('부원 메뉴'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('임원으로 지정'));
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(TextButton, '지정'));
    await tester.pumpAndSettle();
    expect(find.text('부원 2명 · 임원 2명'), findsOneWidget);

    // 다시 부원으로 변경
    await tester.tap(find.byTooltip('부원 메뉴'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('부원으로 변경'));
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(TextButton, '변경'));
    await tester.pumpAndSettle();
    expect(find.text('부원 2명 · 임원 1명'), findsOneWidget);

    // 내보내기 (사유 입력)
    await tester.tap(find.byTooltip('부원 메뉴'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('내보내기'));
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextField), '한 학기 동안 활동 불참');
    await tester.tap(find.widgetWithText(FilledButton, '내보내기'));
    await tester.pumpAndSettle();
    expect(find.text('김부원님을 내보냈어요.'), findsOneWidget);
    expect(find.text('부원 1명 · 임원 1명'), findsOneWidget);
  });

  testWidgets('회장은 바로 탈퇴할 수 없고, 부원 목록에서 회장을 위임할 수 있다',
      (tester) async {
    await pumpApp(tester);
    await tester.enterText(loginField(0), FakeAuthRepository.validEmail);
    await tester.enterText(
        loginField(1), FakeAuthRepository.validPassword);
    await tester.tap(find.widgetWithText(FilledButton, '로그인'));
    await tester.pumpAndSettle();

    // 가입 안 한 CATS에는 ⋮ 없음
    await tester.tap(find.text('CATS'));
    await tester.pumpAndSettle();
    expect(find.byTooltip('더보기'), findsNothing);
    await tester.pageBack();
    await tester.pumpAndSettle();

    // 학생1이 회장인 울림 → 탈퇴 누르면 위임 안내
    await tester.enterText(find.byType(TextField).first, '울림');
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(Card, '울림'));
    await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('더보기'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('동아리 탈퇴'));
    await tester.pumpAndSettle();
    expect(find.text('회장은 바로 탈퇴할 수 없어요'), findsOneWidget);

    // [부원 목록] → 회장 배지 → 김부원에게 위임 → 상세 화면으로 돌아옴
    await tester.tap(find.widgetWithText(TextButton, '부원 목록'));
    await tester.pumpAndSettle();
    expect(find.text('회장'), findsOneWidget);
    await tester.tap(find.byTooltip('부원 메뉴'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('회장 위임'));
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(TextButton, '위임'));
    await tester.pumpAndSettle();

    expect(find.text('김부원님에게 회장을 위임했어요.'), findsOneWidget);
    expect(find.text('부원 목록'), findsNothing); // 부원 목록 화면을 벗어남
  });

  testWidgets('부원이 아니면 부원 전용 글은 자물쇠로 보이고 열리지 않는다', (tester) async {
    await pumpApp(tester);
    await tester.enterText(loginField(0), FakeAuthRepository.validEmail);
    await tester.enterText(
        loginField(1), FakeAuthRepository.validPassword);
    await tester.tap(find.widgetWithText(FilledButton, '로그인'));
    await tester.pumpAndSettle();

    await tester.enterText(find.byType(TextField).first, 'COSMIC');
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(Card, 'COSMIC'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('게시판 1'));
    await tester.pumpAndSettle();

    expect(find.text('부원 전용 게시물이에요'), findsOneWidget);
    await tester.tap(find.text('부원 전용 게시물이에요'));
    await tester.pumpAndSettle();
    expect(find.text('동아리 부원만 볼 수 있는 게시물이에요.'), findsOneWidget);
    expect(find.byType(CircularProgressIndicator), findsNothing); // 상세로 안 넘어감
  });

  testWidgets('글쓰기에서 부원 전용을 고르면 안내 문구가 바뀐다', (tester) async {
    await pumpApp(tester);
    await tester.enterText(loginField(0), FakeAuthRepository.validEmail);
    await tester.enterText(
        loginField(1), FakeAuthRepository.validPassword);
    await tester.tap(find.widgetWithText(FilledButton, '로그인'));
    await tester.pumpAndSettle();

    await tester.enterText(find.byType(TextField).first, '울림');
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(Card, '울림'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('글쓰기'));
    await tester.pumpAndSettle();

    expect(find.text('모든 학생이 보고 댓글을 달 수 있어요.'), findsOneWidget);
    await tester.tap(find.widgetWithText(ChoiceChip, '부원 전용'));
    await tester.pumpAndSettle();
    expect(find.textContaining('동아리 부원만 보고 댓글을 달 수 있어요'), findsOneWidget);
    expect(find.text('글을 올리면 동아리 부원들에게 알림이 가요.'), findsOneWidget);
  });

  group('AI 작성 도우미 사용 조건', () {
    Future<void> pumpPanel(WidgetTester tester, MockAiRepository repo) async {
      await tester.pumpWidget(
        Provider<AiRepository>.value(
          value: repo,
          child: MaterialApp(
            theme: AppTheme.light,
            home: Scaffold(
              body: AiAssistPanel(
                postType: 'NOTICE',
                titleController: TextEditingController(),
                contentController:
                    TextEditingController(text: '신입 부원 모집해요'),
              ),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();
    }

    testWidgets('쓸 수 없는 사용자에게는 AI 도우미가 보이지 않는다', (tester) async {
      await pumpPanel(tester, MockAiRepository(allowed: false));
      expect(find.text('AI 작성 도우미'), findsNothing);
    });

    testWidgets('오늘 횟수를 다 쓰면 버튼이 막히고 안내가 뜬다', (tester) async {
      await pumpPanel(tester, MockAiRepository(dailyLimit: 1));
      expect(find.text('오늘 1/1회 남음'), findsOneWidget);

      await tester.tap(find.text('문장 다듬기'));
      await tester.pumpAndSettle();
      await tester.tap(find.widgetWithText(OutlinedButton, '닫기'));
      await tester.pumpAndSettle();

      expect(find.text('오늘 0/1회 남음'), findsOneWidget);
      expect(find.text('오늘 사용 횟수를 모두 썼어요. 내일 다시 이용해 주세요.'),
          findsOneWidget);
      final chip = tester.widget<ActionChip>(
          find.widgetWithText(ActionChip, '문장 다듬기'));
      expect(chip.onPressed, isNull);
    });
  });

  testWidgets('마이 → 회원 탈퇴: 비밀번호가 틀리면 안내, 맞으면 탈퇴 후 시작 화면',
      (tester) async {
    await pumpApp(tester);
    await tester.enterText(loginField(0), FakeAuthRepository.validEmail);
    await tester.enterText(
        loginField(1), FakeAuthRepository.validPassword);
    await tester.tap(find.widgetWithText(FilledButton, '로그인'));
    await tester.pumpAndSettle();

    await tester.tap(find.text('마이'));
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(TextButton, '회원 탈퇴'));
    await tester.pumpAndSettle();
    expect(find.text('탈퇴하기 전에 확인해 주세요'), findsOneWidget);

    // 동의 체크 전에는 버튼 비활성
    final button = find.widgetWithText(FilledButton, '탈퇴하기');
    await tester.ensureVisible(button);
    expect(tester.widget<FilledButton>(button).onPressed, isNull);

    // 틀린 비밀번호 → 안내, 로그인 상태 유지
    await tester.enterText(find.byType(TextFormField), 'wrong-password');
    await tester.tap(find.byType(Checkbox));
    await tester.pumpAndSettle();
    await tester.tap(button);
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(TextButton, '탈퇴'));
    await tester.pumpAndSettle();
    expect(find.text('비밀번호가 올바르지 않아요.'), findsOneWidget);
    expect(find.text('탈퇴하기 전에 확인해 주세요'), findsOneWidget);

    // 맞는 비밀번호 → 탈퇴 → 시작 화면
    await tester.enterText(
        find.byType(TextFormField), FakeAuthRepository.validPassword);
    await tester.tap(button);
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(TextButton, '탈퇴'));
    await tester.pumpAndSettle();
    expect(find.text('우리 학교 동아리, 한 곳에서'), findsOneWidget);
  });

  testWidgets('회원가입: 학번은 10자리 숫자, 이미 있는 학번이면 안내', (tester) async {
    await pumpApp(tester);
    await tester.tap(find.widgetWithText(TextButton, '회원가입'));
    await tester.pumpAndSettle();

    Finder field(int index) => find.byType(TextFormField).at(index);
    await tester.enterText(field(0), '새학생');
    await tester.enterText(field(1), '20240400'); // 8자리
    await tester.enterText(field(2), 'new@cbnu.ac.kr');
    await tester.enterText(field(3), '123456'); // 메일로 받은 인증 코드
    await tester.enterText(field(4), 'password1');
    await tester.enterText(field(5), 'password1');
    await tester.ensureVisible(find.byType(Checkbox));
    await tester.tap(find.byType(Checkbox)); // [필수] 개인정보 동의

    final button = find.widgetWithText(FilledButton, '가입하기');
    await tester.ensureVisible(button);
    await tester.tap(button);
    await tester.pumpAndSettle();
    expect(find.text('학번은 숫자 10자리로 입력해주세요.'), findsOneWidget);

    await tester.enterText(field(1), FakeAuthRepository.takenStudentNo);
    await tester.ensureVisible(button);
    await tester.tap(button);
    await tester.pumpAndSettle();
    expect(find.text('학번은 숫자 10자리로 입력해주세요.'), findsNothing);
    expect(find.text('이미 가입된 학번이에요.'), findsOneWidget);
  });

  testWidgets('즐겨찾기한 동아리만 새 글 알림을 켜고 끌 수 있다', (tester) async {
    await pumpApp(tester);
    await tester.enterText(loginField(0), FakeAuthRepository.validEmail);
    await tester.enterText(loginField(1), FakeAuthRepository.validPassword);
    await tester.tap(find.widgetWithText(FilledButton, '로그인'));
    await tester.pumpAndSettle();

    await tester.enterText(find.byType(TextField).first, '울림');
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(Card, '울림'));
    await tester.pumpAndSettle();

    // 즐겨찾기 전에는 알림 버튼 없음
    expect(find.byTooltip('새 글 알림 끄기'), findsNothing);
    await tester.tap(find.byTooltip('즐겨찾기'));
    await tester.pumpAndSettle();

    // 즐겨찾기하면 알림 켜짐 → 끄기 (울림 부원이라 부원 공지 안내)
    await tester.tap(find.byTooltip('새 글 알림 끄기'));
    await tester.pumpAndSettle();
    expect(find.text('새 글 알림을 껐어요. 부원 전용 공지는 계속 알려 드려요.'),
        findsOneWidget);

    await tester.tap(find.byTooltip('새 글 알림 켜기'));
    await tester.pumpAndSettle();
    expect(find.text('새 글 알림을 켰어요.'), findsOneWidget);

    // 즐겨찾기 해제하면 알림 버튼도 사라짐
    await tester.tap(find.byTooltip('즐겨찾기 해제'));
    await tester.pumpAndSettle();
    expect(find.byTooltip('새 글 알림 켜기'), findsNothing);
    expect(find.byTooltip('새 글 알림 끄기'), findsNothing);
  });

  group('AI 동아리 추천', () {
    Future<void> openRecommendTab(WidgetTester tester) async {
      await tester.enterText(loginField(0), FakeAuthRepository.validEmail);
      await tester.enterText(
          loginField(1), FakeAuthRepository.validPassword);
      await tester.tap(find.widgetWithText(FilledButton, '로그인'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('추천'));
      await tester.pumpAndSettle();
    }

    Future<void> submit(WidgetTester tester) async {
      final button = find.widgetWithText(FilledButton, '추천받기');
      await tester.ensureVisible(button);
      await tester.tap(button);
      await tester.pumpAndSettle();
    }

    testWidgets('입력하고 추천받으면 추천 이유와 근거가 보인다', (tester) async {
      await pumpApp(tester);
      await openRecommendTab(tester);

      // 아무것도 입력하지 않으면 버튼 비활성
      final button = find.widgetWithText(FilledButton, '추천받기');
      await tester.ensureVisible(button);
      expect(tester.widget<FilledButton>(button).onPressed, isNull);
      expect(find.text('오늘 5/5회 남음'), findsOneWidget);

      await tester.enterText(find.byType(TextFormField), '밴드는 처음인데 괜찮은 곳');
      await tester.pumpAndSettle();
      await submit(tester);

      expect(find.text('울림'), findsOneWidget);
      expect(find.text('추천 근거'), findsOneWidget);
      expect(find.textContaining('울림 정기 공연 안내'), findsOneWidget);

      // 다시 입력 → 입력 내용 유지, 남은 횟수 줄어듦
      await tester.tap(find.text('다시 입력'));
      await tester.pumpAndSettle();
      await tester.ensureVisible(find.text('오늘 4/5회 남음'));
      expect(find.text('오늘 4/5회 남음'), findsOneWidget);
    });

    testWidgets('맞는 동아리가 없으면 안내, 횟수를 다 쓰면 버튼이 막힌다',
        (tester) async {
      await pumpApp(tester, recommendLimit: 1);
      await openRecommendTab(tester);

      await tester.enterText(find.byType(TextFormField), '요리하고 싶어요');
      await tester.pumpAndSettle();
      await submit(tester);
      expect(find.text('딱 맞는 동아리를 못 찾았어요'), findsOneWidget);

      await tester.tap(find.text('다시 입력'));
      await tester.pumpAndSettle();
      final button = find.widgetWithText(FilledButton, '추천받기');
      await tester.ensureVisible(button);
      expect(tester.widget<FilledButton>(button).onPressed, isNull);
      expect(find.text('오늘 추천 횟수를 모두 썼어요. 내일 다시 추천받을 수 있어요.'),
          findsOneWidget);
    });
  });

  group('비밀번호', () {
    Future<void> login(WidgetTester tester) async {
      await tester.enterText(loginField(0), FakeAuthRepository.validEmail);
      await tester.enterText(
          loginField(1), FakeAuthRepository.validPassword);
      await tester.tap(find.widgetWithText(FilledButton, '로그인'));
      await tester.pumpAndSettle();
    }

    Future<void> fillAndSubmit(WidgetTester tester, String current,
        {String button = '비밀번호 변경'}) async {
      final fields = find.byType(TextFormField);
      await tester.enterText(fields.at(0), current);
      await tester.enterText(fields.at(1), 'newpass123');
      await tester.enterText(fields.at(2), 'newpass123');
      final submit = find.widgetWithText(FilledButton, button);
      await tester.ensureVisible(submit);
      await tester.tap(submit);
      await tester.pumpAndSettle();
    }

    testWidgets('마이 → 비밀번호 변경: 현재 비밀번호가 틀리면 안내, 맞으면 변경',
        (tester) async {
      await pumpApp(tester);
      await login(tester);
      await tester.tap(find.text('마이'));
      await tester.pumpAndSettle();
      await tester.tap(find.widgetWithText(ListTile, '비밀번호 변경'));
      await tester.pumpAndSettle();

      // 틀린 현재 비밀번호 → 입력칸 안내, 로그인 유지
      await fillAndSubmit(tester, 'wrong-password');
      expect(find.text('현재 비밀번호가 올바르지 않아요.'), findsOneWidget);

      // 맞는 비밀번호 → 안내 후 마이로 돌아옴
      await fillAndSubmit(tester, FakeAuthRepository.validPassword);
      expect(find.text('비밀번호를 변경했어요.'), findsOneWidget);
      expect(find.widgetWithText(FilledButton, '비밀번호 변경'), findsNothing);
    });

    testWidgets('임시 비밀번호로 로그인하면 변경 화면으로 가고, 바꾸면 다시 로그인한다',
        (tester) async {
      await pumpApp(tester, auth: FakeAuthRepository()..mustChange = true);
      await login(tester);

      expect(find.textContaining('임시 비밀번호로 로그인했어요'), findsOneWidget);
      expect(find.widgetWithText(TextButton, '로그아웃'), findsOneWidget);
      expect(find.textContaining('어떤 동아리를'), findsNothing);

      await fillAndSubmit(tester, FakeAuthRepository.validPassword,
          button: '새 비밀번호 저장');
      expect(find.text('비밀번호를 변경했어요. 새 비밀번호로 로그인해 주세요.'),
          findsOneWidget);
      expect(find.text('Club-it 로그인'), findsOneWidget); // 로그인 화면
    });

    testWidgets('비밀번호 찾기: 임시 비밀번호 확인 → 새 비밀번호 → 다시 로그인',
        (tester) async {
      await pumpApp(tester, auth: FakeAuthRepository()..mustChange = true);
      await tester.tap(find.text('비밀번호를 잊으셨나요?'));
      await tester.pumpAndSettle();
      expect(find.text('비밀번호 찾기'), findsOneWidget);

      // 틀린 임시 비밀번호 → 안내
      final fields = find.byType(TextFormField);
      await tester.enterText(fields.at(0), FakeAuthRepository.validEmail);
      await tester.enterText(fields.at(1), 'wrong-temp');
      await tester.tap(find.widgetWithText(FilledButton, '확인'));
      await tester.pumpAndSettle();
      expect(find.text('이메일 또는 임시 비밀번호가 올바르지 않아요.'), findsOneWidget);

      // 맞으면 새 비밀번호 설정 화면 (임시 비밀번호는 다시 묻지 않음)
      await tester.enterText(fields.at(1), FakeAuthRepository.validPassword);
      await tester.tap(find.widgetWithText(FilledButton, '확인'));
      await tester.pumpAndSettle();
      expect(find.textContaining('임시 비밀번호가 확인됐어요'), findsOneWidget);
      expect(find.byType(TextFormField), findsNWidgets(2));

      await tester.enterText(find.byType(TextFormField).at(0), 'newpass123');
      await tester.enterText(find.byType(TextFormField).at(1), 'newpass123');
      final save = find.widgetWithText(FilledButton, '새 비밀번호 저장');
      await tester.ensureVisible(save);
      await tester.tap(save);
      await tester.pumpAndSettle();
      // 바로 로그인되지 않고 로그인 화면으로
      expect(find.text('Club-it 로그인'), findsOneWidget);
      expect(find.textContaining('어떤 동아리를'), findsNothing);
    });

    testWidgets('관리자는 사용자에게 임시 비밀번호를 발급할 수 있다', (tester) async {
      await tester.pumpWidget(
        Provider<AdminRepository>(
          create: (_) => MockAdminRepository(),
          child: MaterialApp(theme: AppTheme.light, home: const AdminScreen()),
        ),
      );
      await tester.pumpAndSettle();

      // 관리자 계정 줄에는 메뉴 없음 → 사용자 4명 중 3명
      expect(find.byTooltip('사용자 메뉴'), findsNWidgets(3));

      await tester.tap(find.byTooltip('사용자 메뉴').first);
      await tester.pumpAndSettle();
      await tester.tap(find.text('임시 비밀번호 발급'));
      await tester.pumpAndSettle();
      await tester.tap(find.widgetWithText(TextButton, '발급'));
      await tester.pumpAndSettle();

      final temp = tester.widget<SelectableText>(
          find.byKey(const ValueKey('temp-password')));
      expect(temp.data, 'Tmp7kQ2xPa');
      await tester.tap(find.widgetWithText(TextButton, '닫기'));
      await tester.pumpAndSettle();
      expect(find.byKey(const ValueKey('temp-password')), findsNothing);
    });
  });
}
