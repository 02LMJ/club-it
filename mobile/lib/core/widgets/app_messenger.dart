import 'package:flutter/material.dart';

/// 화면과 상관없이(예: 로그인 만료로 자동 로그아웃될 때) 알림을 띄우기 위한 전역 키
/// MaterialApp.router 의 scaffoldMessengerKey 로 연결되어 있음 (app.dart)
final appMessengerKey = GlobalKey<ScaffoldMessengerState>();

void showAppMessage(String message) {
  appMessengerKey.currentState
    ?..hideCurrentSnackBar()
    ..showSnackBar(SnackBar(content: Text(message)));
}
