import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:provider/provider.dart';

import '../../core/network/api_exception.dart';
import '../../core/theme/app_colors.dart';
import '../../core/theme/app_sizes.dart';
import '../../core/theme/app_text_styles.dart';
import '../../core/widgets/app_badge.dart';
import '../../core/widgets/app_card.dart';
import '../../core/widgets/category_chip.dart';
import '../../core/widgets/confirm_dialog.dart';
import '../../core/widgets/placeholder_view.dart';
import '../../data/models/admin_user.dart';
import '../../data/repositories/admin_repository.dart';

/// S13 관리자 메뉴 (시스템 관리자만)
/// [사용자] 이름·이메일·학번 검색, 권한별 보기, 동아리 등록 권한(OFFICER) 지정·회수,
///         ⋮ → 임시 비밀번호 발급 (비밀번호를 잊은 학생, 본인 확인은 관리자가 직접)
/// [등록 권한 현황] OFFICER별로 임원인 동아리
class AdminScreen extends StatelessWidget {
  const AdminScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return DefaultTabController(
      length: 2,
      child: Scaffold(
        appBar: AppBar(
          title: const Text('관리자 메뉴'),
          bottom: const TabBar(
            labelColor: AppColors.textPrimary,
            unselectedLabelColor: AppColors.textHint,
            indicatorColor: AppColors.primary,
            tabs: [
              Tab(text: '사용자'),
              Tab(text: '등록 권한 현황'),
            ],
          ),
        ),
        // 탭을 옮길 때마다 새로 그려서 최신 상태를 불러옴
        body: const TabBarView(
          children: [_UsersTab(), _OfficersTab()],
        ),
      ),
    );
  }
}

/// [사용자] 탭
class _UsersTab extends StatefulWidget {
  const _UsersTab();

  @override
  State<_UsersTab> createState() => _UsersTabState();
}

class _UsersTabState extends State<_UsersTab> {
  /// (서버 role, 칩 글자). null = 전체
  static const _filters = <(String?, String)>[
    (null, '전체'),
    ('STUDENT', '학생'),
    ('OFFICER', '등록 권한'),
    ('ADMIN', '관리자'),
  ];

  final _search = TextEditingController();
  String? _role;
  List<AdminUser> _users = [];
  bool _isLoading = true;
  String? _error;
  int? _busyId;

  AdminRepository get _repo => context.read<AdminRepository>();

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _search.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    setState(() {
      _isLoading = true;
      _error = null;
    });
    try {
      final users = await _repo.fetchUsers(role: _role, query: _search.text);
      if (mounted) setState(() => _users = users);
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    } catch (_) {
      if (mounted) setState(() => _error = '사용자 목록을 불러오지 못했어요.');
    } finally {
      if (mounted) setState(() => _isLoading = false);
    }
  }

  void _snack(String message) {
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(message)));
  }

  /// 학생 → 등록 권한 부여, 등록 권한 → 학생으로 회수
  Future<void> _toggleRole(AdminUser u) async {
    final grant = u.role == 'STUDENT';
    final ok = await showConfirmDialog(
      context,
      title: grant ? '동아리 등록 권한 부여' : '동아리 등록 권한 회수',
      message: grant
          ? '${u.name}님에게 동아리 등록 권한을 줄까요?\n새 동아리를 등록하고 그 동아리 임원이 될 수 있어요.'
          : '${u.name}님의 동아리 등록 권한을 회수할까요?\n새 동아리는 등록할 수 없게 되지만, 이미 임원인 동아리는 그대로 운영할 수 있어요.',
      confirmLabel: grant ? '부여' : '회수',
      destructive: !grant,
    );
    if (!ok || !mounted) return;

    setState(() => _busyId = u.id);
    try {
      final updated =
          await _repo.changeRole(u.id, grant ? 'OFFICER' : 'STUDENT');
      if (!mounted) return;
      setState(() {
        _users = [
          for (final e in _users)
            if (e.id != u.id)
              e
            // 권한별로 보고 있으면 바뀐 사람은 목록에서 빠짐
            else if (_role == null || _role == updated.role)
              updated,
        ];
      });
      _snack(grant
          ? '${u.name}님에게 동아리 등록 권한을 부여했어요.'
          : '${u.name}님의 동아리 등록 권한을 회수했어요.');
    } on ApiException catch (e) {
      if (mounted) _snack(e.message);
    } catch (_) {
      if (mounted) _snack('권한을 바꾸지 못했어요. 잠시 후 다시 시도해주세요.');
    } finally {
      if (mounted) setState(() => _busyId = null);
    }
  }

  /// ⋮ → 임시 비밀번호 발급 → 결과 창에서 한 번만 보여줌 (복사 가능)
  Future<void> _issueTempPassword(AdminUser u) async {
    final ok = await showConfirmDialog(
      context,
      title: '임시 비밀번호 발급',
      message: '${u.name}님(${u.email})에게 임시 비밀번호를 발급할까요?\n'
          '지금 비밀번호는 더 이상 쓸 수 없게 되고, 다음 로그인 때 새 비밀번호로 바꿔야 해요.\n'
          '본인인지 꼭 확인한 뒤 발급해 주세요.',
      confirmLabel: '발급',
      destructive: true,
    );
    if (!ok || !mounted) return;

    setState(() => _busyId = u.id);
    try {
      final temp = await _repo.issueTempPassword(u.id);
      if (!mounted) return;
      // 결과 창을 띄우기 전에 로딩 표시를 끔 (창이 열려 있는 동안 스피너가 돌지 않게)
      setState(() => _busyId = null);
      await showDialog<void>(
        context: context,
        barrierDismissible: false,
        builder: (_) => _TempPasswordDialog(name: u.name, password: temp),
      );
    } on ApiException catch (e) {
      if (mounted) _snack(e.message);
    } catch (_) {
      if (mounted) _snack('임시 비밀번호를 발급하지 못했어요. 잠시 후 다시 시도해주세요.');
    } finally {
      if (mounted) setState(() => _busyId = null);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(
            AppSizes.pagePadding,
            AppSizes.gapL,
            AppSizes.pagePadding,
            0,
          ),
          child: TextField(
            controller: _search,
            style: AppTextStyles.body,
            textInputAction: TextInputAction.search,
            onSubmitted: (_) => _load(),
            decoration: InputDecoration(
              hintText: '이름·이메일·학번으로 검색',
              prefixIcon: const Icon(Icons.search_rounded),
              suffixIcon: IconButton(
                tooltip: '검색',
                icon: const Icon(Icons.arrow_forward_rounded),
                onPressed: _load,
              ),
            ),
          ),
        ),
        SizedBox(
          height: 60,
          child: ListView.separated(
            scrollDirection: Axis.horizontal,
            padding: const EdgeInsets.fromLTRB(
                AppSizes.pagePadding, 12, AppSizes.pagePadding, 4),
            itemCount: _filters.length,
            separatorBuilder: (context, index) =>
                const SizedBox(width: AppSizes.gapS),
            itemBuilder: (context, index) {
              final (role, label) = _filters[index];
              return CategoryChip(
                label: label,
                selected: _role == role,
                onTap: () {
                  setState(() => _role = role);
                  _load();
                },
              );
            },
          ),
        ),
        Expanded(
          child: RefreshIndicator(
            color: AppColors.primary,
            onRefresh: _load,
            child: _buildList(),
          ),
        ),
      ],
    );
  }

  Widget _buildList() {
    if (_isLoading && _users.isEmpty) {
      return const Center(child: CircularProgressIndicator());
    }
    if (_users.isEmpty) {
      return ListView(
        physics: const AlwaysScrollableScrollPhysics(),
        children: [
          const SizedBox(height: 80),
          PlaceholderView(
            icon: _error == null
                ? Icons.person_search_outlined
                : Icons.wifi_off_rounded,
            title: _error ?? '조건에 맞는 사용자가 없어요',
          ),
        ],
      );
    }
    return ListView(
      physics: const AlwaysScrollableScrollPhysics(),
      padding: const EdgeInsets.all(AppSizes.pagePadding),
      children: [
        Text('사용자 ${_users.length}명', style: AppTextStyles.label),
        const SizedBox(height: AppSizes.gapM),
        AppCard(
          padding: EdgeInsets.zero,
          child: Column(
            children: [
              for (var i = 0; i < _users.length; i++) ...[
                if (i > 0)
                  const Divider(height: 1, indent: 72, color: AppColors.border),
                _UserTile(
                  user: _users[i],
                  isBusy: _busyId == _users[i].id,
                  onToggle: _busyId == null ? _toggleRole : null,
                  onTempPassword: _busyId == null ? _issueTempPassword : null,
                ),
              ],
            ],
          ),
        ),
      ],
    );
  }
}

/// 사용자 한 명: 이니셜 / 이름 [권한] · 이메일 / [권한 부여]·[권한 회수]
class _UserTile extends StatelessWidget {
  const _UserTile({
    required this.user,
    required this.isBusy,
    required this.onToggle,
    required this.onTempPassword,
  });

  final AdminUser user;
  final bool isBusy;
  final void Function(AdminUser user)? onToggle;
  final void Function(AdminUser user)? onTempPassword;

  @override
  Widget build(BuildContext context) {
    final u = user;
    final Widget? action = switch (u.role) {
      'STUDENT' => OutlinedButton(
          onPressed: onToggle == null ? null : () => onToggle!(u),
          child: const Text('권한 부여'),
        ),
      'OFFICER' => TextButton(
          onPressed: onToggle == null ? null : () => onToggle!(u),
          style: TextButton.styleFrom(foregroundColor: AppColors.error),
          child: const Text('권한 회수'),
        ),
      _ => null, // 관리자 계정은 권한 변경 불가
    };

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
                u.role == 'STUDENT' ? AppColors.tagBackground : AppColors.primary,
            child: Text(
              u.name.isNotEmpty ? u.name.characters.first : '?',
              style: AppTextStyles.label.copyWith(
                color: u.role == 'STUDENT'
                    ? AppColors.textPrimary
                    : AppColors.surface,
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
                        u.name,
                        style: AppTextStyles.subtitle,
                        overflow: TextOverflow.ellipsis,
                      ),
                    ),
                    const SizedBox(width: 6),
                    AppBadge(
                      label: u.roleLabel,
                      color: u.role == 'STUDENT'
                          ? AppColors.textSecondary
                          : AppColors.accent,
                      backgroundColor: AppColors.tagBackground,
                      bold: u.role != 'STUDENT',
                    ),
                  ],
                ),
                Text(
                  u.studentNo == null ? u.email : '${u.studentNo} · ${u.email}',
                  style: AppTextStyles.caption,
                  overflow: TextOverflow.ellipsis,
                ),
              ],
            ),
          ),
          if (action != null) ...[
            const SizedBox(width: AppSizes.gapS),
            isBusy
                ? const SizedBox(
                    width: 20,
                    height: 20,
                    child: CircularProgressIndicator(strokeWidth: 2),
                  )
                : action,
          ],
          // 관리자 계정은 임시 비밀번호 발급 불가 (서버 규칙)
          if (u.role != 'ADMIN')
            PopupMenuButton<String>(
              tooltip: '사용자 메뉴',
              color: AppColors.surface,
              enabled: onTempPassword != null,
              onSelected: (_) => onTempPassword?.call(u),
              itemBuilder: (context) => const [
                PopupMenuItem(value: 'temp', child: Text('임시 비밀번호 발급')),
              ],
            ),
        ],
      ),
    );
  }
}

/// 발급된 임시 비밀번호 (서버에 해시만 남으므로 이 창을 닫으면 다시 볼 수 없음)
class _TempPasswordDialog extends StatelessWidget {
  const _TempPasswordDialog({required this.name, required this.password});

  final String name;
  final String password;

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      backgroundColor: AppColors.surface,
      surfaceTintColor: AppColors.surface,
      title: const Text('임시 비밀번호'),
      content: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text('$name님에게 아래 비밀번호를 전달해 주세요.',
              style: AppTextStyles.body),
          const SizedBox(height: AppSizes.gapL),
          Container(
            padding: const EdgeInsets.symmetric(vertical: AppSizes.gapL),
            decoration: BoxDecoration(
              color: AppColors.tagBackground,
              borderRadius: BorderRadius.circular(AppSizes.radiusS),
            ),
            child: SelectableText(
              password,
              key: const ValueKey('temp-password'),
              textAlign: TextAlign.center,
              style: AppTextStyles.headline
                  .copyWith(fontSize: 24, letterSpacing: 2),
            ),
          ),
          const SizedBox(height: AppSizes.gapM),
          Text(
            '이 창을 닫으면 다시 볼 수 없어요. 로그인하면 바로 새 비밀번호로 바꾸게 돼요.',
            style: AppTextStyles.caption.copyWith(color: AppColors.error),
          ),
        ],
      ),
      actions: [
        TextButton(
          onPressed: () async {
            await Clipboard.setData(ClipboardData(text: password));
            if (context.mounted) {
              ScaffoldMessenger.of(context)
                ..hideCurrentSnackBar()
                ..showSnackBar(
                    const SnackBar(content: Text('임시 비밀번호를 복사했어요.')));
            }
          },
          child: const Text('복사'),
        ),
        TextButton(
          onPressed: () => Navigator.of(context).pop(),
          child: const Text('닫기'),
        ),
      ],
    );
  }
}

/// [등록 권한 현황] 탭: OFFICER별로 임원인 동아리
class _OfficersTab extends StatefulWidget {
  const _OfficersTab();

  @override
  State<_OfficersTab> createState() => _OfficersTabState();
}

class _OfficersTabState extends State<_OfficersTab> {
  List<OfficerSummary> _officers = [];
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
      final officers = await context.read<AdminRepository>().fetchOfficers();
      if (mounted) setState(() => _officers = officers);
    } on ApiException catch (e) {
      if (mounted) setState(() => _error = e.message);
    } catch (_) {
      if (mounted) setState(() => _error = '현황을 불러오지 못했어요.');
    } finally {
      if (mounted) setState(() => _isLoading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return RefreshIndicator(
      color: AppColors.primary,
      onRefresh: _load,
      child: _buildBody(),
    );
  }

  Widget _buildBody() {
    if (_isLoading && _officers.isEmpty) {
      return const Center(child: CircularProgressIndicator());
    }
    if (_officers.isEmpty) {
      return ListView(
        physics: const AlwaysScrollableScrollPhysics(),
        children: [
          const SizedBox(height: 80),
          PlaceholderView(
            icon: _error == null
                ? Icons.badge_outlined
                : Icons.wifi_off_rounded,
            title: _error ?? '동아리 등록 권한이 있는 사용자가 없어요',
          ),
        ],
      );
    }
    return ListView.separated(
      physics: const AlwaysScrollableScrollPhysics(),
      padding: const EdgeInsets.all(AppSizes.pagePadding),
      itemCount: _officers.length,
      separatorBuilder: (context, index) =>
          const SizedBox(height: AppSizes.gapM),
      itemBuilder: (context, index) {
        final o = _officers[index];
        return AppCard(
          padding: const EdgeInsets.all(AppSizes.cardPadding),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(o.name, style: AppTextStyles.subtitle),
              Text(o.email, style: AppTextStyles.caption),
              const SizedBox(height: AppSizes.gapM),
              if (o.clubNames.isEmpty)
                Text(
                  '아직 임원인 동아리가 없어요.',
                  style: AppTextStyles.bodySecondary
                      .copyWith(color: AppColors.textHint),
                )
              else
                Wrap(
                  spacing: AppSizes.gapS,
                  runSpacing: AppSizes.gapS,
                  children: [
                    for (final name in o.clubNames)
                      AppBadge.category(name),
                  ],
                ),
            ],
          ),
        );
      },
    );
  }
}
