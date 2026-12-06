import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:provider/provider.dart';

import '../../core/network/api_exception.dart';
import '../../core/router/route_paths.dart';
import '../../core/theme/app_colors.dart';
import '../../core/theme/app_sizes.dart';
import '../../core/theme/app_text_styles.dart';
import '../../core/widgets/app_badge.dart';
import '../../core/widgets/app_button.dart';
import '../../core/widgets/app_card.dart';
import '../../core/widgets/app_text_field.dart';
import '../../core/widgets/category_chip.dart';
import '../../data/models/club.dart';
import '../../data/models/recommendation.dart';
import '../../data/repositories/recommend_repository.dart';
import '../club/club_provider.dart';

/// S11 AI 추천 탭
/// 관심사·분위기를 입력하면 서버가 동아리 소개·공개 게시물을 검색하고(RAG) LLM이 골라 추천
/// 입력 → 찾는 중 → 결과(최대 3개, 추천 이유 + 근거) 를 한 화면 안에서 바꿔 보여줌
class RecommendScreen extends StatefulWidget {
  const RecommendScreen({super.key});

  @override
  State<RecommendScreen> createState() => _RecommendScreenState();
}

class _RecommendScreenState extends State<RecommendScreen> {
  static const _examples = [
    '밴드는 처음인데 괜찮은 곳',
    '개발 대회에 나가 보고 싶어요',
    '주말에 가볍게 운동하고 싶어요',
  ];

  final _query = TextEditingController();
  final _categories = <String>{};
  bool _recruitingOnly = false;

  bool _statusLoading = true;
  RecommendStatus? _status; // null이면 서버에 추천 기능이 아직 없음
  int _remaining = 0;

  bool _loading = false;
  String? _error;
  RecommendResult? _result;
  String _summary = '';

  @override
  void initState() {
    super.initState();
    _loadStatus();
  }

  @override
  void dispose() {
    _query.dispose();
    super.dispose();
  }

  Future<void> _loadStatus() async {
    RecommendStatus? status;
    try {
      status = await context.read<RecommendRepository>().fetchStatus();
    } catch (_) {
      status = null; // 서버에 API가 없거나(404) 연결 실패 → '준비 중'
    }
    if (!mounted) return;
    setState(() {
      _status = status;
      _remaining = status?.remainingToday ?? 0;
      _statusLoading = false;
    });
  }

  bool get _hasInput =>
      _query.text.trim().isNotEmpty || _categories.isNotEmpty;

  String _buildSummary() {
    final query = _query.text.trim();
    return [
      if (query.isNotEmpty)
        query.length > 20 ? '${query.substring(0, 20)}…' : query,
      ..._categories,
      if (_recruitingOnly) '모집 중',
    ].join(' · ');
  }

  Future<void> _submit() async {
    FocusScope.of(context).unfocus();
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final result = await context.read<RecommendRepository>().recommend(
            query: _query.text.trim(),
            categories: _categories.toList(),
            recruitingOnly: _recruitingOnly,
          );
      if (!mounted) return;
      setState(() {
        _summary = _buildSummary();
        _result = result;
        _remaining = result.remainingToday ?? (_remaining - 1).clamp(0, 999);
      });
    } on ApiException catch (e) {
      if (!mounted) return;
      setState(() {
        if (e.statusCode == 429) _remaining = 0;
        _error = e.message;
      });
    } catch (_) {
      if (!mounted) return;
      setState(() => _error = '추천을 불러오지 못했어요. 잠시 후 다시 시도해 주세요.');
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final Widget body;
    if (_statusLoading) {
      body = const Center(child: CircularProgressIndicator());
    } else if (_status == null || !_status!.enabled) {
      body = const _UnavailableView();
    } else if (_loading) {
      body = const _SearchingView();
    } else if (_result != null) {
      body = _ResultView(
        result: _result!,
        summary: _summary,
        onRetry: () => setState(() => _result = null),
      );
    } else {
      body = _buildInput(context);
    }

    return Scaffold(
      appBar: AppBar(title: const Text('AI 추천')),
      body: body,
    );
  }

  Widget _buildInput(BuildContext context) {
    final categories = context.watch<ClubProvider>().categories;
    final limit = _status!.dailyLimit;
    final usedUp = _remaining <= 0;

    return SingleChildScrollView(
      padding: const EdgeInsets.all(AppSizes.pagePadding),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const _Intro(),
          const SizedBox(height: AppSizes.gapXL),
          AppTextField(
            controller: _query,
            label: '어떤 활동을 하고 싶어요?',
            hintText: '예) 주말에 가볍게 운동하고, 분위기 편한 곳이면 좋겠어요',
            maxLines: 3,
            maxLength: 200,
            onChanged: (_) => setState(() {}),
          ),
          Wrap(
            spacing: AppSizes.gapS,
            runSpacing: AppSizes.gapS,
            children: [
              for (final example in _examples)
                ActionChip(
                  label: Text(example),
                  labelStyle: AppTextStyles.caption
                      .copyWith(color: AppColors.textSecondary),
                  backgroundColor: AppColors.tagBackground,
                  side: BorderSide.none,
                  shape: const StadiumBorder(),
                  onPressed: () => setState(() => _query.text = example),
                ),
            ],
          ),
          const SizedBox(height: AppSizes.gapXL),
          Text('관심 분야 (선택)', style: AppTextStyles.label),
          const SizedBox(height: AppSizes.gapS),
          Wrap(
            spacing: AppSizes.gapS,
            runSpacing: AppSizes.gapS,
            children: [
              for (final category in categories)
                CategoryChip(
                  label: category,
                  selected: _categories.contains(category),
                  onTap: () => setState(() {
                    if (!_categories.remove(category)) _categories.add(category);
                  }),
                ),
            ],
          ),
          const SizedBox(height: AppSizes.gapS),
          CheckboxListTile(
            value: _recruitingOnly,
            onChanged: (v) => setState(() => _recruitingOnly = v ?? false),
            title: Text('지금 모집 중인 동아리만', style: AppTextStyles.body),
            controlAffinity: ListTileControlAffinity.leading,
            contentPadding: EdgeInsets.zero,
            dense: true,
          ),
          const SizedBox(height: AppSizes.gapL),
          AppButton(
            label: '추천받기',
            icon: Icons.auto_awesome,
            onPressed: _hasInput && !usedUp ? _submit : null,
          ),
          const SizedBox(height: AppSizes.gapS),
          Center(
            child: Text(
              usedUp
                  ? '오늘 추천 횟수를 모두 썼어요. 내일 다시 추천받을 수 있어요.'
                  : '오늘 $_remaining/$limit회 남음',
              style: AppTextStyles.caption.copyWith(
                color: usedUp ? AppColors.error : AppColors.textHint,
              ),
            ),
          ),
          if (_error != null && !usedUp) ...[
            const SizedBox(height: AppSizes.gapS),
            Center(
              child: Text(
                _error!,
                textAlign: TextAlign.center,
                style: AppTextStyles.caption.copyWith(color: AppColors.error),
              ),
            ),
          ],
        ],
      ),
    );
  }
}

class _Intro extends StatelessWidget {
  const _Intro();

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        const SizedBox(height: AppSizes.gapS),
        const Center(
          child: CircleAvatar(
            radius: 30,
            backgroundColor: AppColors.tagBackground,
            child: Icon(Icons.auto_awesome, size: 28, color: AppColors.accent),
          ),
        ),
        const SizedBox(height: AppSizes.gapM),
        Center(
          child: Text(
            '나에게 맞는 동아리를\nAI가 찾아드려요',
            textAlign: TextAlign.center,
            style: AppTextStyles.headline.copyWith(fontSize: 22, height: 1.35),
          ),
        ),
        const SizedBox(height: AppSizes.gapS),
        Center(
          child: Text(
            '동아리 소개와 게시물을 바탕으로 추천해 드려요.',
            textAlign: TextAlign.center,
            style: AppTextStyles.bodySecondary,
          ),
        ),
      ],
    );
  }
}

/// 서버에 추천 기능이 없거나 꺼져 있을 때
class _UnavailableView extends StatelessWidget {
  const _UnavailableView();

  @override
  Widget build(BuildContext context) {
    return ListView(
      padding: const EdgeInsets.all(AppSizes.pagePadding),
      children: [
        const _Intro(),
        const SizedBox(height: AppSizes.gapXL),
        AppCard(
          child: Row(
            children: [
              const Icon(Icons.construction_rounded, color: AppColors.textHint),
              const SizedBox(width: AppSizes.gapM),
              Expanded(
                child: Text(
                  '추천 기능을 준비하고 있어요.',
                  style: AppTextStyles.body
                      .copyWith(color: AppColors.textSecondary),
                ),
              ),
            ],
          ),
        ),
      ],
    );
  }
}

class _SearchingView extends StatelessWidget {
  const _SearchingView();

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          const CircularProgressIndicator(),
          const SizedBox(height: AppSizes.gapL),
          Text('동아리 소개와 게시물을 살펴보는 중…', style: AppTextStyles.body),
          const SizedBox(height: AppSizes.gapS),
          Text('잠시만 기다려 주세요', style: AppTextStyles.bodySecondary),
        ],
      ),
    );
  }
}

class _ResultView extends StatelessWidget {
  const _ResultView({
    required this.result,
    required this.summary,
    required this.onRetry,
  });

  final RecommendResult result;
  final String summary;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    final provider = context.watch<ClubProvider>();
    // 앱 목록에 없는 동아리(삭제 등)는 빼고 보여줌
    final entries = [
      for (final item in result.items)
        if (provider.findById(item.clubId) case final club?) (club, item),
    ];

    return SingleChildScrollView(
      padding: const EdgeInsets.all(AppSizes.pagePadding),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              Expanded(
                child: Text(
                  summary.isEmpty ? '추천 결과' : '"$summary" 기준',
                  style: AppTextStyles.bodySecondary,
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                ),
              ),
              TextButton.icon(
                onPressed: onRetry,
                icon: const Icon(Icons.refresh_rounded, size: 18),
                label: const Text('다시 입력'),
              ),
            ],
          ),
          if (result.isMock) ...[
            const SizedBox(height: AppSizes.gapS),
            Text(
              '서버 AI가 연결되지 않아 키워드로만 찾은 예시 결과예요.',
              style: AppTextStyles.caption.copyWith(color: AppColors.accent),
            ),
          ],
          const SizedBox(height: AppSizes.gapM),
          if (entries.isEmpty)
            _EmptyResult(onRetry: onRetry)
          else
            for (var i = 0; i < entries.length; i++) ...[
              _RecommendCard(
                rank: i + 1,
                club: entries[i].$1,
                item: entries[i].$2,
              ),
              const SizedBox(height: AppSizes.gapM),
            ],
          const SizedBox(height: AppSizes.gapS),
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Icon(Icons.info_outline,
                  size: 16, color: AppColors.textHint),
              const SizedBox(width: 6),
              Expanded(
                child: Text(
                  'AI 추천은 참고용이에요. 정확한 정보는 동아리 페이지에서 확인해 주세요.',
                  style:
                      AppTextStyles.caption.copyWith(color: AppColors.textHint),
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }
}

class _EmptyResult extends StatelessWidget {
  const _EmptyResult({required this.onRetry});

  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    return AppCard(
      child: Column(
        children: [
          const Icon(Icons.search_off_rounded,
              size: 36, color: AppColors.textHint),
          const SizedBox(height: AppSizes.gapM),
          Text('딱 맞는 동아리를 못 찾았어요', style: AppTextStyles.subtitle),
          const SizedBox(height: AppSizes.gapS),
          Text(
            '다른 말로 적어 보거나 관심 분야를 바꿔 보세요.',
            textAlign: TextAlign.center,
            style: AppTextStyles.bodySecondary,
          ),
          const SizedBox(height: AppSizes.gapL),
          AppButton(
            label: '전체 동아리 보기',
            variant: AppButtonVariant.outlined,
            onPressed: () => context.go(RoutePaths.home),
          ),
        ],
      ),
    );
  }
}

class _RecommendCard extends StatelessWidget {
  const _RecommendCard({
    required this.rank,
    required this.club,
    required this.item,
  });

  final int rank;
  final Club club;
  final RecommendItem item;

  Future<void> _toggleFavorite(BuildContext context) async {
    final messenger = ScaffoldMessenger.of(context);
    try {
      await context.read<ClubProvider>().toggleFavorite(club.id);
    } catch (_) {
      messenger
        ..hideCurrentSnackBar()
        ..showSnackBar(
            const SnackBar(content: Text('즐겨찾기를 저장하지 못했어요.')));
    }
  }

  @override
  Widget build(BuildContext context) {
    final isFavorite = context.watch<ClubProvider>().isFavorite(club.id);

    return AppCard(
      padding: const EdgeInsets.fromLTRB(18, 10, 8, 18),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              CircleAvatar(
                radius: 12,
                backgroundColor: AppColors.primary,
                child: Text(
                  '$rank',
                  style: AppTextStyles.caption.copyWith(
                    color: AppColors.surface,
                    fontWeight: FontWeight.w700,
                  ),
                ),
              ),
              const SizedBox(width: AppSizes.gapS),
              Flexible(
                child: Text(
                  club.name,
                  style: AppTextStyles.title,
                  overflow: TextOverflow.ellipsis,
                ),
              ),
              const SizedBox(width: AppSizes.gapS),
              AppBadge.category(club.category),
              const SizedBox(width: 6),
              AppBadge.recruiting(club.isRecruiting),
              const Spacer(),
              IconButton(
                onPressed: () => _toggleFavorite(context),
                tooltip: isFavorite ? '즐겨찾기 해제' : '즐겨찾기',
                icon: Icon(
                  isFavorite ? Icons.star_rounded : Icons.star_outline_rounded,
                  color:
                      isFavorite ? AppColors.favorite : AppColors.textPrimary,
                ),
              ),
            ],
          ),
          Padding(
            padding: const EdgeInsets.only(right: 10),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                const SizedBox(height: AppSizes.gapS),
                Text(item.reason, style: AppTextStyles.body),
                if (item.evidence.isNotEmpty) ...[
                  const SizedBox(height: AppSizes.gapM),
                  _EvidenceBox(clubId: club.id, evidence: item.evidence),
                ],
                const SizedBox(height: AppSizes.gapM),
                AppButton(
                  label: '자세히 보기',
                  variant: AppButtonVariant.outlined,
                  onPressed: () =>
                      context.push(RoutePaths.clubDetail(club.id)),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

/// 추천 근거: 누르면 동아리 상세(소개글) 또는 게시물 상세로 이동
class _EvidenceBox extends StatelessWidget {
  const _EvidenceBox({required this.clubId, required this.evidence});

  final int clubId;
  final List<RecommendEvidence> evidence;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.fromLTRB(12, 10, 12, 6),
      decoration: BoxDecoration(
        color: AppColors.tagBackground,
        borderRadius: BorderRadius.circular(AppSizes.radiusS),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            '추천 근거',
            style: AppTextStyles.caption.copyWith(
              color: AppColors.textSecondary,
              fontWeight: FontWeight.w700,
            ),
          ),
          const SizedBox(height: 4),
          for (final e in evidence)
            InkWell(
              onTap: () => context.push(e.isPost
                  ? RoutePaths.postDetail(e.postId!)
                  : RoutePaths.clubDetail(clubId)),
              child: Padding(
                padding: const EdgeInsets.symmetric(vertical: 4),
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Icon(
                      e.isPost
                          ? Icons.article_outlined
                          : Icons.description_outlined,
                      size: 16,
                      color: AppColors.textSecondary,
                    ),
                    const SizedBox(width: 6),
                    Expanded(
                      child: Text.rich(
                        TextSpan(children: [
                          TextSpan(
                            text: '${e.title}  ',
                            style: const TextStyle(fontWeight: FontWeight.w700),
                          ),
                          TextSpan(text: e.snippet),
                        ]),
                        style: AppTextStyles.caption
                            .copyWith(color: AppColors.textSecondary),
                        maxLines: 2,
                        overflow: TextOverflow.ellipsis,
                      ),
                    ),
                  ],
                ),
              ),
            ),
        ],
      ),
    );
  }
}
