import '../../core/network/api_client.dart';
import '../models/user.dart';

/// 회원가입·로그인·회원 탈퇴 관련 서버 요청
abstract class AuthRepository {
  /// 로그인 성공 시 access_token 반환
  Future<String> login({required String email, required String password});

  /// 같은 이메일·학번이 이미 있으면 409
  Future<void> signup({
    required String name,
    required String email,
    required String password,
    required String studentNo,
  });

  Future<User> fetchMe();

  /// 비밀번호 변경 (임시 비밀번호를 받은 경우 그 임시 비밀번호가 현재 비밀번호)
  /// 401 현재 비밀번호 틀림 / 400 같은 비밀번호 / 422 8자 미만 / 429 여러 번 틀림
  Future<void> changePassword({
    required String currentPassword,
    required String newPassword,
  });

  /// 회원 탈퇴 (비밀번호로 본인 확인)
  /// 비밀번호가 틀리면 401, 마지막 임원인 동아리가 있으면 409
  Future<void> deleteAccount(String password);
}

/// 실제 서버(FastAPI)와 통신하는 구현
class ApiAuthRepository implements AuthRepository {
  ApiAuthRepository(this._api);

  final ApiClient _api;

  @override
  Future<String> login({
    required String email,
    required String password,
  }) async {
    final data = await _api.post(
      '/auth/login',
      body: {'email': email, 'password': password},
    );
    return (data as Map<String, dynamic>)['access_token'] as String;
  }

  @override
  Future<void> signup({
    required String name,
    required String email,
    required String password,
    required String studentNo,
  }) async {
    await _api.post(
      '/auth/signup',
      body: {
        'name': name,
        'email': email,
        'password': password,
        'student_no': studentNo,
      },
    );
  }

  @override
  Future<User> fetchMe() async {
    final data = await _api.get('/auth/me');
    return User.fromJson(data as Map<String, dynamic>);
  }

  /// PATCH /auth/me/password
  /// 현재 비밀번호가 틀려서 오는 401은 '토큰 만료'가 아니므로 자동 로그아웃하지 않음
  @override
  Future<void> changePassword({
    required String currentPassword,
    required String newPassword,
  }) async {
    await _api.patch(
      '/auth/me/password',
      body: {
        'current_password': currentPassword,
        'new_password': newPassword,
      },
      logoutOn401: false,
    );
  }

  /// DELETE /auth/me
  /// 비밀번호가 틀려서 오는 401은 '토큰 만료'가 아니므로 자동 로그아웃하지 않음
  @override
  Future<void> deleteAccount(String password) async {
    await _api.delete('/auth/me',
        body: {'password': password}, logoutOn401: false);
  }
}
