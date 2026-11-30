import 'package:flutter/material.dart';

import '../../../core/theme/app_colors.dart';
import '../../../core/theme/app_sizes.dart';
import '../../../core/theme/app_text_styles.dart';
import '../../../core/utils/date_format.dart';
import '../../../core/widgets/app_badge.dart';
import '../../../core/widgets/app_card.dart';
import '../../../data/models/post.dart';

/// 게시판 목록의 게시물 한 줄
/// [공지] (🔒부원 전용) 제목
/// 본문 미리보기 (2줄)
/// 작성자 · 날짜 · 💬 N
/// 내가 부원이 아니면(locked) 제목·내용 대신 안내만 보이고, 누르면 안내 문구만 띄움
class PostTile extends StatelessWidget {
  const PostTile({super.key, required this.post, this.onTap});

  final Post post;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    final meta = AppTextStyles.caption.copyWith(color: AppColors.textHint);

    if (post.locked) return _LockedTile(post: post, meta: meta);

    return AppCard(
      onTap: onTap,
      padding: const EdgeInsets.all(AppSizes.cardPadding),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              AppBadge.postType(post.typeLabel, isNotice: post.isNotice),
              if (post.isMembersOnly) ...[
                const SizedBox(width: 6),
                const MembersOnlyBadge(),
              ],
              const SizedBox(width: AppSizes.gapS),
              Expanded(
                child: Text(
                  post.title,
                  style: AppTextStyles.subtitle.copyWith(fontSize: 17),
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                ),
              ),
            ],
          ),
          const SizedBox(height: AppSizes.gapS),
          Text(
            post.content,
            style: AppTextStyles.bodySecondary,
            maxLines: 2,
            overflow: TextOverflow.ellipsis,
          ),
          const SizedBox(height: AppSizes.gapM),
          Row(
            children: [
              Text(post.authorName, style: meta),
              Text('  ·  ', style: meta),
              Text(formatShortDate(post.createdAt), style: meta),
              const Spacer(),
              const Icon(Icons.chat_bubble_outline,
                  size: 15, color: AppColors.textHint),
              const SizedBox(width: 4),
              Text('${post.commentCount}', style: meta),
            ],
          ),
        ],
      ),
    );
  }
}

/// '부원 전용' 작은 뱃지 (목록·상세 공용)
class MembersOnlyBadge extends StatelessWidget {
  const MembersOnlyBadge({super.key});

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
      decoration: BoxDecoration(
        color: AppColors.tagBackground,
        borderRadius: BorderRadius.circular(AppSizes.radiusS),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          const Icon(Icons.lock_outline_rounded,
              size: 13, color: AppColors.textSecondary),
          const SizedBox(width: 3),
          Text('부원 전용',
              style: AppTextStyles.caption
                  .copyWith(color: AppColors.textSecondary)),
        ],
      ),
    );
  }
}

/// 부원이 아니라서 내용이 가려진 부원 전용 글
class _LockedTile extends StatelessWidget {
  const _LockedTile({required this.post, required this.meta});

  final Post post;
  final TextStyle meta;

  @override
  Widget build(BuildContext context) {
    return AppCard(
      onTap: () => ScaffoldMessenger.of(context)
        ..hideCurrentSnackBar()
        ..showSnackBar(const SnackBar(
            content: Text('동아리 부원만 볼 수 있는 게시물이에요.'))),
      padding: const EdgeInsets.all(AppSizes.cardPadding),
      child: Row(
        children: [
          const Icon(Icons.lock_outline_rounded, color: AppColors.textHint),
          const SizedBox(width: AppSizes.gapM),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  '부원 전용 게시물이에요',
                  style: AppTextStyles.body
                      .copyWith(color: AppColors.textSecondary),
                ),
                const SizedBox(height: 4),
                Row(
                  children: [
                    Text(post.typeLabel, style: meta),
                    Text('  ·  ', style: meta),
                    Text(formatShortDate(post.createdAt), style: meta),
                  ],
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
