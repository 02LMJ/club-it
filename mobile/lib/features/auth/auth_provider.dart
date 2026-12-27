import 'dart:async';

import 'package:flutter/foundation.dart';

import '../../core/network/api_exception.dart';
import '../../core/storage/token_storage.dart';
import '../../data/models/user.dart';
import '../../data/repositories/auth_repository.dart';

/// 로그인 상태 관리.
/// GoRouter가 이 객체를 구독(refreshListenable)하고 있어서,
/// 로그인/로그아웃 시 자동으로 화면이 이동한다.
class AuthProvider extends ChangeNotifier {
  AuthProvider(this._repository, this._tokenStorage);

  final AuthRepository _repository;
  final TokenStorage _tokenStorage;

  User? _user;

  User? get user => _user;
  bool get isLoggedIn => _user != null;

  /// 임시 비밀번호로 로그인한 상태 → router가 비밀번호 변경 화면으로만 보냄
  bool get mustChangePassword => _user?.mustChangePassword ?? false;

  /// '비밀번호를 잊으셨나요?'에서 입력한 임시 비밀번호 (변경 화면에서 다시 묻지 않으려고 잠깐 보관)
  String? _tempPassword;
  String? get tempPassword => _tempPassword;

  /// 앱 시작 시: 저장된 토큰이 있으면 서버에 확인해서 자동 로그인
  Future<void> restore() async {
    final token = await _tokenStorage.read();
    if (token == null) return;
    try {
      _user = await _repository.fetchMe().timeout(const Duration(seconds: 3));
    } on ApiException catch (e) {
      // 토큰 만료·잘못된 토큰이면 삭제. 서버가 꺼진 경우에는 토큰을 남겨둔다.
      if (e.isUnauthorized) await _tokenStorage.clear();
    } on TimeoutException {
      // 서버 응답 없음 → 로그인 화면부터 시작
    }
    notifyListeners();
  }

  /// 실패하면 [ApiException]을 던진다 (화면에서 메시지 표시).
  Future<void> login({required String email, required String password}) async {
    final token = await _repository.login(
      email: email.trim(),
      password: password,
    );
    await _tokenStorage.save(token);
    try {
      _user = await _repository.fetchMe();
    } catch (_) {
      await _tokenStorage.clear();
      rethrow;
    }
    notifyListeners();
  }

  /// '비밀번호를 잊으셨나요?' → 이메일 + 관리자에게 받은 임시 비밀번호로 확인
  /// 맞으면 로그인되고, router가 새 비밀번호 입력 화면으로 보냄. 틀리면 [ApiException]
  Future<void> loginWithTempPassword({
    required String email,
    required String tempPassword,
  }) async {
    _tempPassword = tempPassword;
    try {
      await login(email: email, password: tempPassword);
    } catch (_) {
      _tempPassword = null;
      rethrow;
    }
    // 임시 비밀번호가 아니라 원래 비밀번호였으면 그냥 로그인된 것
    if (!mustChangePassword) _tempPassword = null;
  }

  /// 가입 인증 코드 메일 요청. 실패하면 [ApiException]
  Future<void> requestSignupCode(String email) =>
      _repository.requestSignupCode(email.trim());

  /// 회원가입 후 바로 로그인까지 진행
  Future<void> signup({
    required String name,
    required String email,
    required String password,
    required String studentNo,
    String? code,
  }) async {
    await _repository.signup(
      name: name.trim(),
      email: email.trim(),
      password: password,
      studentNo: studentNo.trim(),
      code: code?.trim(),
    );
    await login(email: email, password: password);
  }

  /// 사용 중 관리자가 권한을 바꿨을 수 있으니 서버에서 내 정보를 다시 받음
  /// (홈 새로고침·탭 이동 때 호출) 실패하면 지금 정보를 그대로 유지
  Future<void> refreshUser() async {
    if (_user == null) return;
    try {
      final me = await _repository.fetchMe();
      final current = _user!;
      // 바뀐 게 있을 때만 화면 갱신
      if (me.role != current.role ||
          me.name != current.name ||
          me.email != current.email) {
        _user = me;
        notifyListeners();
      }
    } catch (_) {}
  }

  /// 비밀번호 변경. 실패하면 [ApiException]
  /// 임시 비밀번호 상태(비밀번호 찾기·임시 비밀번호 로그인)였으면 바꾼 뒤 로그아웃 →
  /// 사용자가 새 비밀번호로 직접 다시 로그인
  /// (평소 변경은 바뀌는 정보가 없으므로 알리지 않음 → 라우터가 다시 계산되지 않음)
  Future<void> changePassword({
    required String currentPassword,
    required String newPassword,
  }) async {
    final newToken = await _repository.changePassword(
      currentPassword: currentPassword,
      newPassword: newPassword,
    );
    // 서버가 예전 토큰을 무효로 만들었으므로 새 토큰으로 바꿔 둠 (안 하면 다음 요청에서 로그아웃됨)
    if (newToken != null) await _tokenStorage.save(newToken);
    _tempPassword = null;
    if (mustChangePassword) await logout();
  }

  /// 회원 탈퇴 → 성공하면 로그아웃 (router가 시작 화면으로 이동)
  /// 실패하면 [ApiException]을 그대로 던짐 (화면에서 안내)
  Future<void> deleteAccount(String password) async {
    await _repository.deleteAccount(password);
    await logout();
  }

  Future<void> logout() async {
    await _tokenStorage.clear();
    _user = null;
    _tempPassword = null;
    notifyListeners();
  }

  /// 사용 중 서버가 401(토큰 만료)을 보냈을 때 ApiClient가 호출
  void handleUnauthorized() {
    if (_user == null) return;
    logout();
  }
}
