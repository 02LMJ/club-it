import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import 'app.dart';
import 'core/network/api_client.dart';
import 'core/network/api_config.dart';
import 'core/storage/token_storage.dart';
import 'core/widgets/app_messenger.dart';
import 'data/repositories/admin_repository.dart';
import 'data/repositories/ai_repository.dart';
import 'data/repositories/auth_repository.dart';
import 'data/repositories/club_admin_repository.dart';
import 'data/repositories/club_repository.dart';
import 'data/repositories/membership_repository.dart';
import 'data/repositories/notification_repository.dart';
import 'data/repositories/post_repository.dart';
import 'data/repositories/recommend_repository.dart';
import 'features/auth/auth_provider.dart';
import 'features/club/club_provider.dart';
import 'features/mypage/membership_provider.dart';
import 'features/notification/notification_provider.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();

  final tokenStorage = TokenStorage();
  final apiClient = ApiClient(
    baseUrl: ApiConfig.baseUrl,
    tokenStorage: tokenStorage,
  );
  final authProvider = AuthProvider(ApiAuthRepository(apiClient), tokenStorage);
  apiClient.onUnauthorized = () {
    // 다른 기기에서 비밀번호를 바꿨거나 로그인 기간(24시간)이 지난 경우
    if (authProvider.isLoggedIn) {
      showAppMessage('로그인이 만료됐어요. 다시 로그인해 주세요.');
    }
    authProvider.handleUnauthorized();
  };

  // 저장된 토큰이 있으면 자동 로그인
  await authProvider.restore();

  // 동아리 목록: 실제 서버에서 불러오기 (서버 없이 화면만 볼 때는 MockClubRepository())
  final clubProvider = ClubProvider(ApiClubRepository(apiClient));
  final membershipProvider =
      MembershipProvider(ApiMembershipRepository(apiClient));
  final notificationProvider =
      NotificationProvider(ApiNotificationRepository(apiClient));
  if (authProvider.isLoggedIn) {
    clubProvider.loadClubs();
    membershipProvider.load();
    notificationProvider.load();
  }

  // 로그인하면 내 즐겨찾기·가입 상태가 담긴 목록을 다시 불러오고, 로그아웃하면 비움
  var wasLoggedIn = authProvider.isLoggedIn;
  authProvider.addListener(() {
    if (authProvider.isLoggedIn == wasLoggedIn) return;
    wasLoggedIn = authProvider.isLoggedIn;
    if (wasLoggedIn) {
      clubProvider.loadClubs();
      membershipProvider.load();
      notificationProvider.load();
    } else {
      clubProvider.clear();
      membershipProvider.clear();
      notificationProvider.clear();
    }
  });

  runApp(
    MultiProvider(
      providers: [
        Provider<ApiClient>.value(value: apiClient),
        ChangeNotifierProvider<AuthProvider>.value(value: authProvider),
        ChangeNotifierProvider<ClubProvider>.value(value: clubProvider),
        ChangeNotifierProvider<MembershipProvider>.value(
          value: membershipProvider,
        ),
        ChangeNotifierProvider<NotificationProvider>.value(
          value: notificationProvider,
        ),
        Provider<PostRepository>.value(value: ApiPostRepository(apiClient)),
        Provider<AiRepository>.value(value: ApiAiRepository(apiClient)),
        // 서버 추천 API가 생기기 전 화면 확인용: flutter run --dart-define=MOCK_RECOMMEND=true
        Provider<RecommendRepository>.value(
          value: const bool.fromEnvironment('MOCK_RECOMMEND')
              ? MockRecommendRepository()
              : ApiRecommendRepository(apiClient),
        ),
        Provider<ClubAdminRepository>.value(
          value: ApiClubAdminRepository(apiClient),
        ),
        Provider<AdminRepository>.value(value: ApiAdminRepository(apiClient)),
      ],
      child: const ClubItApp(),
    ),
  );
}
