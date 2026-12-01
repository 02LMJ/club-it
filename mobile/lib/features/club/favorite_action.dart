import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/network/api_exception.dart';
import 'club_provider.dart';

/// 즐겨찾기 별 버튼 공통 동작 (홈·즐겨찾기·상세 화면에서 사용)
/// 서버 저장에 실패하면 별이 원래대로 돌아가고 하단에 안내가 뜬다.
Future<void> toggleFavoriteWithFeedback(BuildContext context, int clubId) async {
  final messenger = ScaffoldMessenger.of(context);
  final provider = context.read<ClubProvider>();
  try {
    await provider.toggleFavorite(clubId);
  } on ApiException catch (e) {
    messenger.showSnackBar(SnackBar(content: Text(e.message)));
  }
}

/// 즐겨찾기한 동아리의 새 글 알림 켜기/끄기 (상세 화면 🔔 버튼)
/// [isMember]면 끌 때 '부원 전용 공지는 계속 온다'는 안내를 덧붙임
Future<void> toggleNotifyWithFeedback(
  BuildContext context,
  int clubId, {
  bool isMember = false,
}) async {
  final messenger = ScaffoldMessenger.of(context);
  final provider = context.read<ClubProvider>();
  try {
    await provider.toggleNotify(clubId);
    final on = provider.isNotifyOn(clubId);
    final message = on
        ? '새 글 알림을 켰어요.'
        : isMember
            ? '새 글 알림을 껐어요. 부원 전용 공지는 계속 알려 드려요.'
            : '새 글 알림을 껐어요.';
    messenger
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(message)));
  } on ApiException catch (e) {
    messenger
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(e.message)));
  } catch (_) {
    messenger
      ..hideCurrentSnackBar()
      ..showSnackBar(const SnackBar(content: Text('알림 설정을 저장하지 못했어요.')));
  }
}
