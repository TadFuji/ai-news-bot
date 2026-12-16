// Render only text nodes. Archives with no optional data retain their original articles.
window.renderEditorial = function (data, container) {
    const node = (tag, text, css) => {
        const el = document.createElement(tag);
        if (typeof text === 'string') el.textContent = text;
        if (css) el.className = css;
        return el;
    };
    const articles = data.articles || [];
    const headlines = document.getElementById('headlines');
    if (!articles.length || !headlines) return;
    const guided = articles.map((a, i) => ({a, i})).filter(({a}) => a.guide && a.guide.audience && a.guide.point).slice(0, 4);
    const picks = guided.length ? guided : articles.slice(0, 3).map((a, i) => ({a, i}));
    headlines.replaceChildren(node('h2', guided.length ? 'あなたに合ったニュース' : (articles.length >= 3 ? '今朝の3大ニュース' : '今朝の注目ニュース')));
    const addJump = (i, content, target, css) => {
        const jump = node('a', '', css);
        jump.href = '#' + target;
        jump.append(...content);
        jump.addEventListener('click', () => {
            document.querySelector('.filter-btn[data-filter="all"]')?.click();
            if (container.classList.contains('bookmarks-only')) document.querySelector('[data-mode="full"]')?.click();
            document.getElementById('rank-' + (i + 1))?.classList.add('expanded');
            const dest = document.getElementById(target);
            if (dest) {
                dest.tabIndex = -1;
                dest.focus({preventScroll: true});
            }
        });
        headlines.append(jump);
    };
    picks.forEach(({a, i}) => {
        const headline = node('div');
        if (guided.length) headline.append(node('b', a.guide.audience), node('div', a.guide.point));
        else headline.append(node('strong', a.one_liner || a.title));
        addJump(i, [node('span', String(i + 1).padStart(2, '0')), headline], 'rank-' + (i + 1));
    });
    const lessonIndex = articles.findIndex(a => a.mini_lesson?.prompt);
    const perspectiveIndex = articles.findIndex(a => a.perspective?.body && a.perspective.angle);
    for (const [i, type, label, text] of [
        [lessonIndex, 'practice', '今日のイチオシ実践', articles[lessonIndex]?.mini_lesson.label],
        [perspectiveIndex, 'view', '編集部の視点', articles[perspectiveIndex]?.perspective.angle],
    ]) {
        if (i >= 0) addJump(i, [node('b', label), node('div', (text || '詳しく読む') + ' →')], type + '-' + (i + 1), 'editorial-jump');
    }
    articles.forEach((a, i) => {
        const card = document.getElementById('rank-' + (i + 1));
        if (!card) return;
        const box = (title) => {
            const panel = node('section', '', 'edition-box');
            panel.append(node('h3', title));
            card.querySelector('.news-meta').before(panel);
            return panel;
        };
        if (i === 0 && a.editor_reason) {
            const reason = box('なぜ今日の1位か　編集長の視点');
            reason.append(node('p', a.editor_reason));
            card.querySelector('.news-summary').after(reason);
            if (a.editor_reason === a.why_important) card.querySelector('.news-why')?.setAttribute('hidden', '');
        }
        if (a.previous_summary && /^\d{4}-\d{2}-\d{2}$/.test(a.previous_date)) {
            const previous = box('前回お伝えしたこと');
            const link = node('a', a.previous_date + ' の朝刊を読む');
            link.href = '?json=' + a.previous_date + '.json';
            previous.append(node('p', a.previous_summary), link);
        }
        const cmp = a.comparison;
        if (cmp && Array.isArray(cmp.rows) && cmp.rows.length === 2) {
            const comparison = box(cmp.task + 'で比べる');
            const table = node('table', '', 'compare');
            const head = table.createTHead().insertRow();
            head.append(node('th', '出典'));
            cmp.rows.forEach(row => {
                const heading = node('th');
                const link = node('a', row.service);
                if (/^https?:\/\//i.test(row.url)) link.href = row.url;
                link.rel = 'noreferrer';
                heading.append(link, node('br'), node('small', row.date));
                head.append(heading);
            });
            const body = table.createTBody();
            for (const key of ['日本', '言語', '料金', '端末', '対象', '提供時期']) {
                const tr = body.insertRow();
                tr.append(node('th', key));
                cmp.rows.forEach(row => tr.append(node('td', row.access?.[key] || '未確認')));
            }
            comparison.append(table, node('p', cmp.advice));
        }
        // There is intentionally no production network destination.
        if (window.location.origin === 'http://127.0.0.1:8795') {
            const day = (data.updated || '').replace(/年|月/g, '-').replace('日', '');
            const age = (Date.now() + 9 * 3600000) / 86400000 - Date.parse(day) / 86400000;
            if (age >= 0 && age < 7) {
                const panel = box('この記事の感想');
                const status = node('p', '日付、記事の順位、感想別の件数だけを集計します。');
                status.setAttribute('role', 'status');
                const key = 'ai-vote-' + day + '-' + i;
                let done = false;
                try { done = localStorage.getItem(key) === '1'; } catch {}
                const buttons = [];
                for (const [choice, label] of [['useful', '役に立った'], ['try', '後で試したい'], ['more', 'もっと知りたい']]) {
                    const btn = node('button', label, 'card-action-btn');
                    btn.type = 'button';
                    btn.disabled = done;
                    buttons.push(btn);
                    btn.addEventListener('click', async () => {
                        buttons.forEach(b => b.disabled = true);
                        try {
                            const response = await fetch('/votes', {
                                method: 'POST', credentials: 'omit', referrerPolicy: 'no-referrer', redirect: 'error',
                                headers: {'Content-Type': 'application/json'},
                                body: JSON.stringify({day, rank: i + 1, choice})
                            });
                            if (!response.ok) throw Error();
                            status.textContent = 'ご協力ありがとうございました。';
                            try { localStorage.setItem(key, '1'); } catch {}
                        } catch {
                            status.textContent = '送信できませんでした。';
                            buttons.forEach(b => b.disabled = false);
                        }
                    });
                    panel.append(btn);
                }
                if (done) status.textContent = '回答済みです。';
                panel.append(status);
            }
        }
        if (i === perspectiveIndex) {
            const p = a.perspective;
            const panel = box('編集部の視点　' + p.angle);
            panel.id = 'view-' + (i + 1);
            if (p.title && /^\d{4}-\d{2}-\d{2}$/.test(p.date)) {
                const link = node('a', p.date + ' 掲載　' + p.title);
                link.href = '?json=' + p.date + '.json';
                panel.append(link);
            }
            panel.append(node('p', p.body));
        }
        if (a.decision && a.decision.label && a.decision.reason) {
            const panel = box(a.decision.label);
            panel.classList.add('decision');
            panel.append(node('p', a.decision.reason));
            card.querySelector('.news-summary').after(panel);
        }
        if (a.unknown) box('まだ分かっていないこと').append(node('p', a.unknown));
        if (a.lesson_from_case) box('事例から学ぶこと').append(node('p', a.lesson_from_case));
        const why = card.querySelector('.news-why');
        if (why && a.why_important && (a.guide || a.decision || a.unknown || perspectiveIndex >= 0)) why.textContent = '編集部の見方　' + a.why_important;
        const r = a.reaction;
        if (r && /^https:\/\/(?:news\.ycombinator\.com\/item\?id=\d+|www\.reddit\.com\/comments\/[a-z0-9]+\/_\/[a-z0-9]+\/)$/.test(r.url)) {
            const discussion = box(r.source + ' のコメントから');
            const link = node('a', '該当コメントを読む');
            link.href = r.url;
            link.rel = 'noreferrer';
            discussion.append(node('p', r.topic + 'に触れたコメントがありました。投稿者個人の意見です。'), link);
        }
        if (a.mini_lesson && typeof a.mini_lesson.prompt === 'string') {
            const practice = box((i === lessonIndex ? '今日のイチオシ実践　' : '今日のミニ実習　') + (a.mini_lesson.label || ''));
            practice.id = 'practice-' + (i + 1);
            const example = node('p', a.mini_lesson.prompt, 'lesson-text');
            const copy = node('button', 'プロンプトをコピー', 'card-action-btn');
            copy.type = 'button';
            copy.setAttribute('aria-live', 'polite');
            copy.addEventListener('click', async (event) => {
                event.stopPropagation();
                try {
                    await navigator.clipboard.writeText(example.textContent);
                    copy.textContent = 'コピーしました';
                } catch {
                    const range = document.createRange();
                    range.selectNodeContents(example);
                    window.getSelection().removeAllRanges();
                    window.getSelection().addRange(range);
                    copy.textContent = '選択した文章をコピーしてください';
                }
            });
            practice.append(example, copy);
            if (a.mini_lesson.check) practice.append(node('h3', '結果の確認'), node('p', a.mini_lesson.check));
        }
        if (a.access) {
            const terms = box(a.service ? a.service + ' の利用条件' : '利用条件');
            const list = node('dl', '', 'service-terms');
            Object.entries(a.access).forEach(([k, v]) => list.append(node('dt', k), node('dd', v)));
            terms.append(list, node('small', '掲載時点の情報です。未確認の項目は、元記事や公式の案内をご確認ください。'));
        }
    });
};
