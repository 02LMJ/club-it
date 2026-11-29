import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:provider/provider.dart';

import '../mypage/membership_provider.dart';
import '../notification/notification_provider.dart';
import '../auth/auth_provider.dart';

/// 하단 탭 4개(홈·내 동아리·AI 추천·마이)를 감싸는 틀
/// 즐겨찾기는 홈 위쪽 [즐겨찾는 동아리], 알림은 홈 오른쪽 위 🔔로 옮김
class MainShell extends StatelessWidget {
  const MainShell({super.key, required this.navigationShell});

  final StatefulNavigationShell navigationShell;

  void _onTap(BuildContext context, int index) {
    // 탭을 옮길 때마다 알림을 새로 불러와 🔔 배지 숫자를 최신으로 유지
    context.read<NotificationProvider>().load();
    // 관리자가 권한을 바꿨을 수 있으니 내 정보도 새로 받음
    context.read<AuthProvider>().refreshUser();
    // 내 동아리 탭을 누를 때마다 가입 현황을 새로 불러옴
    if (index == 1) context.read<MembershipProvider>().load();
    // 이미 선택된 탭을 다시 누르면 그 탭의 첫 화면으로
    navigationShell.goBranch(
      index,
      initialLocation: index == navigationShell.currentIndex,
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: navigationShell,
      bottomNavigationBar: NavigationBar(
        selectedIndex: navigationShell.currentIndex,
        onDestinationSelected: (index) => _onTap(context, index),
        destinations: const [
          NavigationDestination(
            icon: Icon(Icons.home_outlined),
            selectedIcon: Icon(Icons.home),
            label: '홈',
          ),
          NavigationDestination(
            icon: Icon(Icons.groups_outlined),
            selectedIcon: Icon(Icons.groups),
            label: '내 동아리',
          ),
          NavigationDestination(
            icon: Icon(Icons.auto_awesome_outlined),
            selectedIcon: Icon(Icons.auto_awesome),
            label: 'AI 추천',
          ),
          NavigationDestination(
            icon: Icon(Icons.person_outline),
            selectedIcon: Icon(Icons.person),
            label: '마이',
          ),
        ],
      ),
    );
  }
}
