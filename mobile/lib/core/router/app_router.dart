import 'package:go_router/go_router.dart';

import '../../features/auth/auth_provider.dart';
import '../../features/auth/login_screen.dart';
import '../../features/auth/forgot_password_screen.dart';
import '../../features/auth/signup_screen.dart';
import '../../features/auth/welcome_screen.dart';
import '../../features/club/club_apply_screen.dart';
import '../../features/club/club_detail_screen.dart';
import '../../features/club/club_list_screen.dart';
import '../../features/admin/admin_screen.dart';
import '../../features/club_admin/applications_screen.dart';
import '../../features/club_admin/club_form_screen.dart';
import '../../features/club_admin/members_screen.dart';
import '../../features/dev/design_preview_screen.dart';
import '../../features/my_clubs/my_clubs_screen.dart';
import '../../features/mypage/change_password_screen.dart';
import '../../features/mypage/my_screen.dart';
import '../../features/mypage/withdraw_screen.dart';
import '../../features/notification/notification_screen.dart';
import '../../features/post/post_detail_screen.dart';
import '../../features/recommend/recommend_screen.dart';
import '../../features/post/post_edit_screen.dart';
import '../../features/shell/main_shell.dart';
import 'route_paths.dart';

/// 앱 전체 화면 이동 규칙.
///
/// /welcome, /login, /signup  로그인 전 화면
/// /forgot-password           비밀번호를 잊었을 때 (이메일 + 임시 비밀번호 확인)
/// /, /my-clubs, /recommend, /my  하단 탭 4개 (MainShell 안에서 열림)
/// /notifications             알림 (홈 오른쪽 위 🔔)
/// /clubs/:id, /posts/:id     상세 화면 (하단 탭 없이 전체 화면)
/// /clubs/:id/posts/new       게시물 작성, /posts/:id/edit 게시물 수정
/// /clubs/:id/applications    가입 신청 관리 (임원)
/// /clubs/:id/members         부원 목록 (임원)
/// /clubs/new, /clubs/:id/edit 동아리 등록 / 정보 수정·삭제
/// /admin                     관리자 메뉴
/// /withdraw                  회원 탈퇴
/// /password                  비밀번호 변경 (임시 비밀번호 로그인 시 이 화면만 열림)
GoRouter createRouter(AuthProvider auth) {
  return GoRouter(
    initialLocation: RoutePaths.home,
    // 로그인 상태가 바뀌면 redirect를 다시 검사
    refreshListenable: auth,
    redirect: (context, state) {
      final location = state.matchedLocation;
      final isAuthPage = location == RoutePaths.welcome ||
          location == RoutePaths.login ||
          location == RoutePaths.signup ||
          location == RoutePaths.forgotPassword;

      // 로그인 안 했으면 시작 화면으로
      if (!auth.isLoggedIn && !isAuthPage) return RoutePaths.welcome;
      // 임시 비밀번호로 로그인했으면 새 비밀번호로 바꾸기 전에는 변경 화면만
      if (auth.mustChangePassword) {
        return location == RoutePaths.changePassword
            ? null
            : RoutePaths.changePassword;
      }
      // 로그인 했는데 로그인 화면이면 홈으로
      if (auth.isLoggedIn && isAuthPage) return RoutePaths.home;
      return null;
    },
    routes: [
      GoRoute(
        path: RoutePaths.welcome,
        builder: (context, state) => const WelcomeScreen(),
      ),
      GoRoute(
        path: RoutePaths.login,
        builder: (context, state) => const LoginScreen(),
      ),
      GoRoute(
        path: RoutePaths.signup,
        builder: (context, state) => const SignupScreen(),
      ),
      GoRoute(
        path: RoutePaths.forgotPassword,
        builder: (context, state) => const ForgotPasswordScreen(),
      ),

      // 하단 탭: 탭마다 화면 상태(스크롤 위치 등)를 따로 유지
      StatefulShellRoute.indexedStack(
        builder: (context, state, navigationShell) =>
            MainShell(navigationShell: navigationShell),
        branches: [
          StatefulShellBranch(routes: [
            GoRoute(
              path: RoutePaths.home,
              builder: (context, state) => const ClubListScreen(),
            ),
          ]),
          StatefulShellBranch(routes: [
            GoRoute(
              path: RoutePaths.myClubs,
              builder: (context, state) => const MyClubsScreen(),
            ),
          ]),
          StatefulShellBranch(routes: [
            GoRoute(
              path: RoutePaths.recommend,
              builder: (context, state) => const RecommendScreen(),
            ),
          ]),
          StatefulShellBranch(routes: [
            GoRoute(
              path: RoutePaths.my,
              builder: (context, state) => const MyScreen(),
            ),
          ]),
        ],
      ),

      // 상세 화면
      // 알림 (홈 오른쪽 위 🔔)
      GoRoute(
        path: RoutePaths.notifications,
        builder: (context, state) => const NotificationScreen(),
      ),
      // 비밀번호 변경 (마이 → 비밀번호 변경, 또는 임시 비밀번호 로그인 직후 강제)
      GoRoute(
        path: RoutePaths.changePassword,
        builder: (context, state) => const ChangePasswordScreen(),
      ),
      // 회원 탈퇴 (마이 → 회원 탈퇴)
      GoRoute(
        path: RoutePaths.withdraw,
        builder: (context, state) => const WithdrawScreen(),
      ),
      // 관리자 메뉴 (시스템 관리자만, 서버에서도 관리자 확인)
      GoRoute(
        path: RoutePaths.admin,
        builder: (context, state) => const AdminScreen(),
      ),
      // 동아리 등록 (OFFICER 권한) — '/clubs/:clubId'보다 먼저 있어야 'new'가 번호로 읽히지 않음
      GoRoute(
        path: RoutePaths.clubNew,
        builder: (context, state) => const ClubFormScreen(),
      ),
      GoRoute(
        path: '/clubs/:clubId',
        builder: (context, state) =>
            ClubDetailScreen(clubId: _idParam(state, 'clubId')),
        routes: [
          GoRoute(
            path: 'apply',
            builder: (context, state) =>
                ClubApplyScreen(clubId: _idParam(state, 'clubId')),
          ),
          // 임원: 게시물 작성
          GoRoute(
            path: 'posts/new',
            builder: (context, state) =>
                PostEditScreen(clubId: _idParam(state, 'clubId')),
          ),
          // 임원: 가입 신청 관리
          GoRoute(
            path: 'applications',
            builder: (context, state) =>
                ApplicationsScreen(clubId: _idParam(state, 'clubId')),
          ),
          // 임원: 부원 목록
          GoRoute(
            path: 'members',
            builder: (context, state) =>
                MembersScreen(clubId: _idParam(state, 'clubId')),
          ),
          // 임원: 동아리 정보 수정·삭제
          GoRoute(
            path: 'edit',
            builder: (context, state) =>
                ClubFormScreen(clubId: _idParam(state, 'clubId')),
          ),
        ],
      ),
      GoRoute(
        path: '/posts/:postId',
        builder: (context, state) =>
            PostDetailScreen(postId: _idParam(state, 'postId')),
        routes: [
          // 작성자: 게시물 수정
          GoRoute(
            path: 'edit',
            builder: (context, state) =>
                PostEditScreen(postId: _idParam(state, 'postId')),
          ),
        ],
      ),

      // 개발용: 공통 디자인 요소 미리보기
      GoRoute(
        path: RoutePaths.designPreview,
        builder: (context, state) => const DesignPreviewScreen(),
      ),
    ],
  );
}

int _idParam(GoRouterState state, String name) =>
    int.tryParse(state.pathParameters[name] ?? '') ?? -1;
