import re

from .common import InfoExtractor
from ..utils import clean_html, int_or_none, js_to_json


class ThreadsIE(InfoExtractor):
    _VALID_URL = r'https?://(?:www\.)?threads\.(?:com|net)/(?:@[^/]+/post|t)/(?P<id>[A-Za-z0-9_-]+)'
    _TESTS = [{
        'url': 'https://www.threads.com/@meta/post/DRPvjVUjqwh',
        'info_dict': {
            'id': 'DRPvjVUjqwh',
            'ext': 'mp4',
            'title': str,
            'description': str,
            'uploader': 'meta',
            'thumbnail': r're:https?://.*',
        },
        'params': {'skip_download': True},
    }, {
        'url': 'https://www.threads.com/@wandererthroughspace/post/DSt-PPQk22D',
        'info_dict': {
            'id': 'DSt-PPQk22D',
            'title': str,
            'description': str,
            'uploader': 'wandererthroughspace',
        },
        'playlist_mincount': 2,
        'params': {'skip_download': True},
    }, {
        'url': 'https://www.threads.com/@m.a.t.t.mm/post/DStODUXjKaA',
        'only_matching': True,
    }, {
        'url': 'https://www.threads.com/@andyha90n/post/DSslQOjCetl',
        'only_matching': True,
    }]

    def _extract_media_entries(self, webpage, video_id):
        formats, thumbnails = [], []
        thumb_urls = set()

        video_matches = list(re.finditer(
            r'"video_versions"\s*:\s*(\[[^\]]+\])', webpage, flags=re.DOTALL))
        chosen_video_pos, next_video_start = None, None

        # Pick the first video block on the page to avoid pulling comment videos
        for idx, video_match in enumerate(video_matches):
            format_keys, current_formats = set(), []
            for fmt in self._parse_json(
                    video_match.group(1), video_id, transform_source=js_to_json, fatal=False) or []:
                url = fmt.get('url')
                key = (fmt.get('type'), url)
                if not url or key in format_keys:
                    continue
                format_keys.add(key)
                fmt_type = fmt.get('type') or fmt.get('id')
                current_formats.append({
                    'url': url,
                    'format_id': str(fmt_type or ''),
                    'width': int_or_none(fmt.get('width')),
                    'height': int_or_none(fmt.get('height')),
                    'tbr': int_or_none(fmt.get('bit_rate')),
                    'quality': int_or_none(fmt_type),
                    'acodec': 'unknown',
                    'ext': 'mp4',
                })

            if current_formats:
                formats = current_formats
                chosen_video_pos = video_match.start()
                if idx + 1 < len(video_matches):
                    next_video_start = video_matches[idx + 1].start()
                break

        thumb_search_space = webpage if chosen_video_pos is None else webpage[chosen_video_pos:next_video_start]
        for image_candidates in re.finditer(
                r'"image_versions2"\s*:\s*{[^}]*"candidates"\s*:\s*(\[[^\]]+\])',
                thumb_search_space, flags=re.DOTALL):
            candidates = self._parse_json(
                image_candidates.group(1), video_id, transform_source=js_to_json, fatal=False) or []
            for thumb in candidates:
                url = thumb.get('url')
                if not url or url in thumb_urls:
                    continue
                thumb_urls.add(url)
                thumbnails.append({
                    'url': url,
                    'width': int_or_none(thumb.get('width')),
                    'height': int_or_none(thumb.get('height')),
                })
            if thumbnails:
                break

        return formats, thumbnails

    def _iter_carousels(self, webpage, video_id):
        pos = 0
        while True:
            idx = webpage.find('"carousel_media"', pos)
            if idx == -1:
                break

            start = webpage.find('[', idx)
            if start == -1:
                break

            depth, end = 0, None
            for i, ch in enumerate(webpage[start:], start):
                if ch == '[':
                    depth += 1
                elif ch == ']':
                    depth -= 1
                    if depth == 0:
                        end = i + 1
                        break

            if end is None:
                break

            raw = webpage[start:end]
            carousel = self._parse_json(raw, video_id, transform_source=js_to_json, fatal=False)
            if carousel:
                yield carousel

            pos = end

    def _build_entry_from_item(self, item, base_title, description, uploader, fallback_id):
        item_id = str(item.get('code') or item.get('pk') or item.get('id') or fallback_id)
        formats, thumbnails = [], []
        format_keys, thumb_urls = set(), set()

        for fmt in item.get('video_versions') or []:
            url = fmt.get('url')
            key = (fmt.get('type'), url)
            if not url or key in format_keys:
                continue
            format_keys.add(key)
            fmt_type = fmt.get('type') or fmt.get('id')
            formats.append({
                'url': url,
                'format_id': str(fmt_type or ''),
                'width': int_or_none(fmt.get('width')),
                'height': int_or_none(fmt.get('height')),
                'tbr': int_or_none(fmt.get('bit_rate')),
                'quality': int_or_none(fmt_type),
                'acodec': 'unknown',
                'ext': 'mp4',
            })

        for thumb in (item.get('image_versions2') or {}).get('candidates') or []:
            url = thumb.get('url')
            if not url or url in thumb_urls:
                continue
            thumb_urls.add(url)
            thumbnails.append({
                'url': url,
                'width': int_or_none(thumb.get('width')),
                'height': int_or_none(thumb.get('height')),
            })

        if formats:
            return {
                'id': item_id,
                'title': base_title,
                'description': description,
                'uploader': uploader,
                'formats': formats,
                'thumbnails': thumbnails,
            }

        if thumbnails:
            image_url = max(thumbnails, key=lambda t: (t.get('width') or 0, t.get('height') or 0)).get('url')
            return {
                'id': item_id,
                'title': base_title,
                'description': description,
                'uploader': uploader,
                'url': image_url,
                'ext': self._search_regex(r'\.([a-zA-Z0-9]+)(?:\?|$)', image_url or '', 'ext', default='jpg'),
                'thumbnails': thumbnails,
            }

        return None

    def _real_extract(self, url):
        shortcode = self._match_id(url)
        webpage = self._download_webpage(url, shortcode)

        # Username from URL if present
        mobj = re.search(r'/@([^/]+)/post/', url)
        uploader = mobj.group(1) if mobj else None

        # Title/description from OG/meta
        title = self._og_search_description(webpage, default=None)
        if not title:
            title = self._html_search_regex(
                (r'"meta":{"title":"([^"]+)"', r'<title>([^<]+)</title>'),
                webpage, 'title', default=f'Threads post {shortcode}')
        base_title = clean_html(title) or f'Threads post {shortcode}'
        description = self._og_search_description(webpage, default=None)

        for carousel in self._iter_carousels(webpage, shortcode):
            if not any(item.get('code') for item in carousel):
                continue
            entries = []
            for idx, item in enumerate(carousel):
                entry = self._build_entry_from_item(
                    item, base_title, description, uploader, f'{shortcode}-{idx}')
                if entry:
                    entries.append(entry)
            if len(entries) > 1:
                return self.playlist_result(entries, playlist_id=shortcode, playlist_title=base_title,
                                            playlist_description=description)

        formats, thumbnails = self._extract_media_entries(webpage, shortcode)
        self._remove_duplicate_formats(formats)

        if not formats:
            image_url = self._og_search_property(('image', 'og:image'), webpage, default=None)
            if thumbnails:
                best_thumb = max(thumbnails, key=lambda t: (t.get('width') or 0, t.get('height') or 0))
                image_url = image_url or best_thumb.get('url')

            if image_url:
                return {
                    'id': shortcode,
                    'title': base_title,
                    'description': description,
                    'uploader': uploader,
                    'url': image_url,
                    'ext': self._search_regex(r'\.([a-zA-Z0-9]+)(?:\?|$)', image_url, 'ext', default='jpg'),
                    'thumbnails': thumbnails or [{'url': image_url}],
                }

        return {
            'id': shortcode,
            'title': base_title,
            'description': description,
            'uploader': uploader,
            'formats': formats,
            'thumbnails': thumbnails,
        }
