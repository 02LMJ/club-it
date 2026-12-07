/// 화면 주소 모음. 주소 문자열을 직접 쓰지 말고 여기 있는 값을 사용한다.
class RoutePaths {
  RoutePaths._();

  // 인증
  static const welcome = '/welcome';
  static const login = '/login';
  static const signup = '/signup';
  static const forgotPassword = '/forgot-password';

  // 하단 탭 4개: 홈 · 내 동아리 · AI 추천 · 마이
  static const home = '/';
  static const myClubs = '/my-clubs';
  static const recommend = '/recommend';
  static const my = '/my';

  // 홈 오른쪽 위 🔔
  static const notifications = '/notifications';

  // 상세 화면 (하단 탭 없이 전체 화면으로 열림)
  static String clubDetail(int clubId) => '/clubs/$clubId';
  static String clubApply(int clubId) => '/clubs/$clubId/apply';
  static String postDetail(int postId) => '/posts/$postId';
  static String postNew(int clubId) => '/clubs/$clubId/posts/new';
  static String clubApplications(int clubId) => '/clubs/$clubId/applications';
  static String clubMembers(int clubId) => '/clubs/$clubId/members';
  static String clubEdit(int clubId) => '/clubs/$clubId/edit';
  static const clubNew = '/clubs/new';
  static const admin = '/admin';
  static const withdraw = '/withdraw';
  static const changePassword = '/password';
  static String postEdit(int postId) => '/posts/$postId/edit';

  // 개발용
  static const designPreview = '/dev/design';
}
