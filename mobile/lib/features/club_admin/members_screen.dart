import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:provider/provider.dart';

import '../../core/network/api_exception.dart';
import '../../core/theme/app_colors.dart';
import '../../core/theme/app_sizes.dart';
import '../../core/theme/app_text_styles.dart';
import '../../core/utils/date_format.dart';
import '../../core/widgets/app_badge.dart';
import '../../core/widgets/app_button.dart';
import '../../core/widgets/app_card.dart';
import '../../core/widgets/confirm_dialog.dart';
import '../../core/widgets/placeholder_view.dart';
import '../../data/models/club_application.dart';
import '../../data/repositories/club_admin_repository.dart';
import '../auth/auth_provider.dart';

/// S11 부원 목록 (동아리 임원)
/// 승인된 부원을 회장 → 임원 → 부원 순으로 보여줌 (이름·학번·이메일·가입일 = 승인일)
/// ⋮ 메뉴
/// - 회장: 임원으로 지정 / 부원으로 변경 / 회장 위임 / 내보내기(부원만)
/// - 회장이 아닌 임원: 부원 내보내기만 (임원 지정·해제·위임은 회장만, 서버 규칙)
/// 본인과 회장 줄에는 메뉴 없음 (본인은 동아리 상세의 [동아리 탈퇴] 이용)
class MembersScreen extends StatefulWidget {
  const MembersScreen({super.key, required this.clubId});

  final int clubId;

  @override
  State<MembersScreen> createState() => _MembersScreenState();
}

class _MembersScreenState extends State<MembersScreen> {
  List<ClubApplication> _members = [];
  bool _isLoading = true;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _isLoading = true;
      _error = null;
    });
    try {
      final members = await context
          .read<ClubAdminRepository>()
          .fetchMembers(widget.clubId);
      if (mounted) setState(() => _members = members);
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    } catch (_) {
      if (mounted) setState(() => _error = '부원 목록을 불러오지 못했어요.');
    } finally {
      if (mounted) setState(() => _isLoading = false);
    }
  }

  void _snack(String message) {
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(message)));
  }

  /// 서버 요청 → 성공하면 안내 + 목록 새로고침, 실패하면 서버 메시지 표시
  Future<void> _run(Future<void> Function() action, String done) async {
    try {
      await action();
      if (!mounted) return;
      _snack(done);
      await _load();
    } on ApiException catch (e) {
      if (mounted) _snack(e.message);
    } catch (_) {
      if (mounted) _snack('처리하지 못했어요. 잠시 후 다시 시도해주세요.');
    }
  }

  Future<void> _changeRole(ClubApplication m, String role) async {
    final toOfficer = role == 'OFFICER';
    final ok = await showConfirmDialog(
      context,
      title: toOfficer ? '임원으로 지정' : '부원으로 변경',
      message: toOfficer
          ? '${m.userName}님을 임원으로 지정할까요?\n게시물 작성, 가입 신청 관리, 부원 관리를 할 수 있게 돼요.'
          : '${m.userName}님을 일반 부원으로 바꿀까요?',
      confirmLabel: toOfficer ? '지정' : '변경',
    );
    if (!ok || !mounted) return;
    final repo = context.read<ClubAdminRepository>();
    await _run(
      () => repo.changeMemberRole(widget.clubId, m.id, role),
      toOfficer
          ? '${m.userName}님을 임원으로 지정했어요.'
          : '${m.userName}님을 부원으로 변경했어요.',
    );
  }

  /// 회장 위임 → 나는 부원이 되어 이 화면(임원 전용)을 볼 수 없으므로 상세 화면으로 돌아감
  Future<void> _transfer(ClubApplication m) async {
    final ok = await showConfirmDialog(
      context,
      title: '회장 위임',
      message: '${m.userName}님에게 회장을 위임할까요?\n'
          '위임하면 나는 일반 부원이 되고, 임원 지정·회장 위임 권한이 넘어가요.',
      confirmLabel: '위임',
      destructive: true,
    );
    if (!ok || !mounted) return;
    final messenger = ScaffoldMessenger.of(context);
    try {
      await context
          .read<ClubAdminRepository>()
          .transferPresident(widget.clubId, m.id);
      if (!mounted) return;
      messenger
        ..hideCurrentSnackBar()
        ..showSnackBar(
            SnackBar(content: Text('${m.userName}님에게 회장을 위임했어요.')));
      context.pop();
    } on ApiException catch (e) {
      if (mounted) _snack(e.message);
    } catch (_) {
      if (mounted) _snack('처리하지 못했어요. 잠시 후 다시 시도해주세요.');
    }
  }

  Future<void> _remove(ClubApplication m) async {
    final reason = await showModalBottomSheet<String>(
      context: context,
      isScrollControlled: true,
      backgroundColor: AppColors.surface,
      shape: const RoundedRectangleBorder(
        borderRadius:
            BorderRadius.vertical(top: Radius.circular(AppSizes.radiusL)),
      ),
      builder: (context) => Padding(
        padding: EdgeInsets.only(
          bottom: MediaQuery.viewInsetsOf(context).bottom,
        ),
        child: SafeArea(child: _RemoveSheet(userName: m.userName)),
      ),
    );
    if (reason == null || !mounted) return; // 닫기
    final repo = context.read<ClubAdminRepository>();
    await _run(
      () => repo.removeMember(widget.clubId, m.id,
          reason: reason.isEmpty ? null : reason),
      '${m.userName}님을 내보냈어요.',
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('부원 목록')),
      body: RefreshIndicator(
        color: AppColors.primary,
        onRefresh: _load,
        child: _buildBody(),
      ),
    );
  }

  Widget _buildBody() {
    if (_isLoading && _members.isEmpty) {
      return const Center(child: CircularProgressIndicator());
    }
    if (_members.isEmpty) {
      return ListView(
        physics: const AlwaysScrollableScrollPhysics(),
        children: [
          const SizedBox(height: 120),
          PlaceholderView(
            icon: _error == null
                ? Icons.groups_outlined
                : Icons.wifi_off_rounded,
            title: _error ?? '아직 부원이 없어요',
          ),
        ],
      );
    }

    final officerCount = _members.where((m) => m.role == 'OFFICER').length;
    final myId = context.watch<AuthProvider>().user?.id;
    final amPresident = _members.any((m) => m.userId == myId && m.isPresident);
    return ListView(
      physics: const AlwaysScrollableScrollPhysics(),
      padding: const EdgeInsets.all(AppSizes.pagePadding),
      children: [
        Text(
          '부원 ${_members.length}명 · 임원 $officerCount명',
          style: AppTextStyles.label,
        ),
        const SizedBox(height: AppSizes.gapM),
        AppCard(
          padding: EdgeInsets.zero,
          child: Column(
            children: [
              for (var i = 0; i < _members.length; i++) ...[
                if (i > 0)
                  const Divider(height: 1, indent: 72, color: AppColors.border),
                _MemberTile(
                  member: _members[i],
                  actions: _actionsFor(_members[i], myId, amPresident),
                  onAction: (action) => switch (action) {
                    'remove' => _remove(_members[i]),
                    'president' => _transfer(_members[i]),
                    _ => _changeRole(_members[i], action),
                  },
                ),
              ],
            ],
          ),
        ),
      ],
    );
  }
}

/// 이 줄에 보여줄 ⋮ 메뉴 (서버 권한 규칙과 같게)
/// 'OFFICER' 임원 지정 / 'MEMBER' 부원으로 변경 / 'president' 회장 위임 / 'remove' 내보내기
List<String> _actionsFor(ClubApplication m, int? myId, bool amPresident) {
  if (m.userId == myId || m.isPresident) return const [];
  final isOfficer = m.role == 'OFFICER';
  if (amPresident) {
    return isOfficer
        ? const ['MEMBER', 'president']
        : const ['OFFICER', 'president', 'remove'];
  }
  // 회장이 아닌 임원: 부원 내보내기만 (임원은 먼저 부원으로 바꿔야 내보낼 수 있음)
  return isOfficer ? const [] : const ['remove'];
}

/// 부원 한 명: 이니셜 / 이름 [회장·임원] · 학번·이메일 / 가입일 / ⋮
class _MemberTile extends StatelessWidget {
  const _MemberTile({
    required this.member,
    required this.actions,
    required this.onAction,
  });

  final ClubApplication member;

  /// 보여줄 메뉴 (비어 있으면 ⋮ 숨김)
  final List<String> actions;
  final void Function(String action) onAction;

  static const _labels = {
    'OFFICER': '임원으로 지정',
    'MEMBER': '부원으로 변경',
    'president': '회장 위임',
    'remove': '내보내기',
  };

  @override
  Widget build(BuildContext context) {
    final m = member;
    final isOfficer = m.role == 'OFFICER';

    return Padding(
      padding: const EdgeInsets.symmetric(
        horizontal: AppSizes.cardPadding,
        vertical: AppSizes.gapM,
      ),
      child: Row(
        children: [
          CircleAvatar(
            radius: 20,
            backgroundColor:
                isOfficer ? AppColors.primary : AppColors.tagBackground,
            child: Text(
              m.userName.isNotEmpty ? m.userName.characters.first : '?',
              style: AppTextStyles.label.copyWith(
                color: isOfficer ? AppColors.surface : AppColors.textPrimary,
              ),
            ),
          ),
          const SizedBox(width: AppSizes.gapM),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Flexible(
                      child: Text(
                        m.userName,
                        style: AppTextStyles.subtitle,
                        overflow: TextOverflow.ellipsis,
                      ),
                    ),
                    if (m.isPresident) ...[
                      const SizedBox(width: 6),
                      const AppBadge(
                        label: '회장',
                        color: AppColors.surface,
                        backgroundColor: AppColors.accent,
                      ),
                    ] else if (isOfficer) ...[
                      const SizedBox(width: 6),
                      const AppBadge(
                        label: '임원',
                        color: AppColors.accent,
                        backgroundColor: AppColors.tagBackground,
                      ),
                    ],
                  ],
                ),
                Text(m.contactLine, style: AppTextStyles.caption),
              ],
            ),
          ),
          Text('${formatDate(m.joinedDate)} 가입',
              style: AppTextStyles.caption),
          if (actions.isNotEmpty)
            PopupMenuButton<String>(
              tooltip: '부원 메뉴',
              color: AppColors.surface,
              onSelected: onAction,
              itemBuilder: (context) => [
                for (final action in actions)
                  PopupMenuItem(
                    value: action,
                    child: Text(
                      _labels[action]!,
                      style: action == 'remove'
                          ? const TextStyle(color: AppColors.error)
                          : null,
                    ),
                  ),
              ],
            )
          else
            const SizedBox(width: 12),
        ],
      ),
    );
  }
}

/// 내보내기: 사유(선택) 입력. 빈칸이면 사유 없이 내보냄
class _RemoveSheet extends StatefulWidget {
  const _RemoveSheet({required this.userName});

  final String userName;

  @override
  State<_RemoveSheet> createState() => _RemoveSheetState();
}

class _RemoveSheetState extends State<_RemoveSheet> {
  final _reason = TextEditingController();

  @override
  void dispose() {
    _reason.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.all(AppSizes.pagePadding),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text('${widget.userName}님 내보내기', style: AppTextStyles.subtitle),
          const SizedBox(height: 4),
          Text(
            '사유를 적으면 본인에게 알림으로 전달돼요. (선택)',
            style: AppTextStyles.bodySecondary,
          ),
          const SizedBox(height: AppSizes.gapL),
          TextField(
            controller: _reason,
            minLines: 2,
            maxLines: 4,
            maxLength: 500,
            style: AppTextStyles.body,
            decoration: const InputDecoration(
              hintText: '예) 한 학기 동안 활동에 참여하지 않았어요.',
            ),
          ),
          const SizedBox(height: AppSizes.gapM),
          AppButton(
            label: '내보내기',
            onPressed: () => Navigator.of(context).pop(_reason.text.trim()),
          ),
        ],
      ),
    );
  }
}
