import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:provider/provider.dart';

import '../../core/router/route_paths.dart';
import '../../core/theme/app_colors.dart';
import '../../core/theme/app_sizes.dart';
import '../../core/theme/app_text_styles.dart';
import '../../core/utils/date_format.dart';
import '../../core/widgets/app_badge.dart';
import '../../core/widgets/app_card.dart';
import '../../data/models/my_membership.dart';
import '../club/club_provider.dart';
import '../mypage/membership_provider.dart';

/// S09 내 동아리 탭
/// 가입한 동아리(회장·임원이면 뱃지) / 가입 신청 현황(대기·거절 사유)
/// 누르면 동아리 상세로 이동 (임원은 상세에서 동아리 관리)
class MyClubsScreen extends StatelessWidget {
  const MyClubsScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final memberships = context.watch<MembershipProvider>();

    return Scaffold(
      appBar: AppBar(title: const Text('내 동아리')),
      body: RefreshIndicator(
        color: AppColors.primary,
        onRefresh: memberships.load,
        child: ListView(
          physics: const AlwaysScrollableScrollPhysics(),
          padding: const EdgeInsets.all(AppSizes.pagePadding),
          children: _buildMemberships(context, memberships),
        ),
      ),
    );
  }

  List<Widget> _buildMemberships(
    BuildContext context,
    MembershipProvider provider,
  ) {
    if (provider.isLoading && provider.items.isEmpty) {
      return const [
        Padding(
          padding: EdgeInsets.symmetric(vertical: 24),
          child: Center(child: CircularProgressIndicator()),
        ),
      ];
    }
    if (provider.errorMessage != null) {
      return [
        Text(provider.errorMessage!,
            style: AppTextStyles.bodySecondary
                .copyWith(color: AppColors.error)),
      ];
    }

    return [
      _Section(
        title: '가입한 동아리',
        emptyText: '아직 가입한 동아리가 없어요.',
        items: provider.joined,
      ),
      const SizedBox(height: AppSizes.gapXL),
      _Section(
        title: '가입 신청 현황',
        emptyText: '진행 중인 가입 신청이 없어요.',
        items: provider.applications,
      ),
    ];
  }
}

class _Section extends StatelessWidget {
  const _Section({
    required this.title,
    required this.emptyText,
    required this.items,
  });

  final String title;
  final String emptyText;
  final List<MyMembership> items;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text('$title ${items.length}', style: AppTextStyles.label),
        const SizedBox(height: AppSizes.gapM),
        if (items.isEmpty)
          Text(emptyText,
              style: AppTextStyles.bodySecondary
                  .copyWith(color: AppColors.textHint))
        else
          for (final m in items) ...[
            _MembershipTile(membership: m),
            const SizedBox(height: AppSizes.gapS),
          ],
      ],
    );
  }
}

/// 신청 한 건: 동아리명·상태 뱃지 / 가입일(승인일)·신청일 / (거절·내보내짐이면) 사유
class _MembershipTile extends StatelessWidget {
  const _MembershipTile({required this.membership});

  final MyMembership membership;

  @override
  Widget build(BuildContext context) {
    final m = membership;
    final isOfficer = m.status == 'APPROVED' && m.role == 'OFFICER';
    // 회장 여부는 동아리 목록(GET /clubs의 is_president)에서 확인
    // 회장은 항상 임원이므로, 위임으로 부원이 됐는데 목록이 예전 값이어도 '회장'으로 안 보이게 임원일 때만 확인
    final isPresident = isOfficer &&
        (context.watch<ClubProvider>().findById(m.clubId)?.isPresident ??
            false);
    final (label, fg, bg) = switch (m.status) {
      'APPROVED' when isPresident =>
        ('회장', AppColors.surface, AppColors.accent),
      'APPROVED' when isOfficer =>
        ('임원', AppColors.accent, AppColors.tagBackground),
      'APPROVED' =>
        ('가입 완료', AppColors.textSecondary, AppColors.tagBackground),
      'PENDING' => (m.statusLabel, AppColors.surface, AppColors.accent),
      _ => (m.statusLabel, AppColors.closed, AppColors.closedBackground),
    };

    return AppCard(
      onTap: () => context.push(RoutePaths.clubDetail(m.clubId)),
      padding: const EdgeInsets.all(AppSizes.gapL),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(
                child: Text(m.clubName,
                    style: AppTextStyles.subtitle.copyWith(fontSize: 17)),
              ),
              AppBadge(label: label, color: fg, backgroundColor: bg),
            ],
          ),
          const SizedBox(height: 4),
          Text(
            m.status == 'APPROVED'
                ? '${formatDate(m.joinedDate)} 가입'
                : '${formatShortDate(m.joinDate)} 신청',
            style: AppTextStyles.caption.copyWith(color: AppColors.textHint),
          ),
          if ((m.status == 'REJECTED' || m.status == 'REMOVED') &&
              (m.rejectReason?.isNotEmpty ?? false)) ...[
            const SizedBox(height: AppSizes.gapS),
            Container(
              width: double.infinity,
              padding: const EdgeInsets.all(AppSizes.gapM),
              decoration: BoxDecoration(
                color: AppColors.background,
                borderRadius: BorderRadius.circular(AppSizes.radiusS),
              ),
              child: Text(
                  '${m.status == 'REMOVED' ? '내보낸 사유' : '거절 사유'}: ${m.rejectReason}',
                  style: AppTextStyles.bodySecondary),
            ),
          ],
        ],
      ),
    );
  }
}
