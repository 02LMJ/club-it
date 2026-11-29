import 'package:flutter/material.dart';

import '../../core/theme/app_colors.dart';
import '../../core/theme/app_sizes.dart';
import '../../core/theme/app_text_styles.dart';
import '../../core/widgets/app_card.dart';

/// S11 AI 추천 탭
/// 관심사·성향을 입력하면 RAG(동아리 소개·게시물 검색 + LLM)로 맞는 동아리를 추천
/// TODO(RAG 추천): 서버 추천 API가 준비되면 입력창·추천 결과 연결
class RecommendScreen extends StatelessWidget {
  const RecommendScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('AI 추천')),
      body: ListView(
        padding: const EdgeInsets.all(AppSizes.pagePadding),
        children: [
          const SizedBox(height: AppSizes.gapXL),
          const Center(
            child: CircleAvatar(
              radius: 36,
              backgroundColor: AppColors.tagBackground,
              child: Icon(Icons.auto_awesome, size: 34, color: AppColors.accent),
            ),
          ),
          const SizedBox(height: AppSizes.gapL),
          Text(
            '나에게 맞는 동아리를\nAI가 찾아드려요',
            textAlign: TextAlign.center,
            style: AppTextStyles.headline.copyWith(fontSize: 24, height: 1.35),
          ),
          const SizedBox(height: AppSizes.gapM),
          Text(
            '관심 있는 활동이나 원하는 분위기를 적으면\n동아리 소개와 게시물을 바탕으로 추천해 드려요.',
            textAlign: TextAlign.center,
            style: AppTextStyles.bodySecondary,
          ),
          const SizedBox(height: AppSizes.gapXL),
          AppCard(
            child: Row(
              children: [
                const Icon(Icons.construction_rounded,
                    color: AppColors.textHint),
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
      ),
    );
  }
}
