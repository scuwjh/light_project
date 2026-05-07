/**
 * 检查头像 URL 是否有效
 * 过滤掉占位符 URL（如 example.com）
 */
export function isValidAvatarUrl(url: string | null | undefined): boolean {
  if (!url) return false;
  if (url.includes('example.com')) return false;
  return true;
}

/**
 * 获取有效的头像 URL，如果无效则返回默认头像
 * @param avatar 头像 URL
 * @param name 名称（用于生成默认头像）
 */
export function getAvatarUrl(avatar: string | null | undefined, name: string): string {
  if (isValidAvatarUrl(avatar)) {
    return avatar!;
  }
  // 返回默认头像
  return '/default-relic-avatar.svg';
}

/**
 * 获取名称的首字符（用于 Avatar 组件的 fallback）
 */
export function getNameInitial(name: string | null | undefined): string {
  return name?.charAt(0) || '?';
}
