/// 게시물 (서버 GET /clubs/{id}/posts, GET /posts/{id} 응답)
class Post {
  const Post({
    required this.id,
    required this.clubId,
    required this.authorId,
    required this.authorName,
    required this.type,
    required this.title,
    required this.content,
    required this.createdAt,
    this.commentCount = 0,
    this.visibility = 'PUBLIC',
    this.locked = false,
  });

  final int id;
  final int clubId;
  final int authorId;
  final String authorName;

  /// RECRUIT(모집글) / NOTICE(공지사항) / PROMO(활동 홍보글)
  final String type;
  final String title;
  final String content;
  final DateTime createdAt;
  final int commentCount;

  /// PUBLIC(전체 공개) / MEMBERS(동아리 부원 전용)
  final String visibility;

  /// 부원 전용 글인데 내가 부원이 아니라 제목·내용이 가려진 상태 (서버가 판단)
  final bool locked;

  bool get isNotice => type == 'NOTICE';
  bool get isMembersOnly => visibility == 'MEMBERS';

  String get typeLabel => switch (type) {
        'RECRUIT' => '모집',
        'NOTICE' => '공지',
        'PROMO' => '홍보',
        _ => '게시물',
      };

  factory Post.fromJson(Map<String, dynamic> json) {
    return Post(
      id: json['post_id'] as int,
      clubId: json['club_id'] as int,
      authorId: json['user_id'] as int,
      authorName: json['author_name'] as String? ?? '',
      type: json['post_type'] as String? ?? 'NOTICE',
      title: json['title'] as String,
      content: json['content'] as String? ?? '',
      createdAt: DateTime.parse(json['created_at'] as String),
      commentCount: json['comment_count'] as int? ?? 0,
      visibility: json['visibility'] as String? ?? 'PUBLIC',
      locked: json['locked'] as bool? ?? false,
    );
  }
}
