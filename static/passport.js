(() => {
    const byId = id => document.getElementById(id);
    const projectSelect = byId('projectSelect');
    projectSelect?.addEventListener('change', () => {
        const url = new URL(location.href);
        url.searchParams.set('id', projectSelect.value);
        location.assign(url);
    });

    const title = byId('pTitle');
    if (!title) return;

    for (const id of ['themeSelect', 'formatSelect']) {
        const select = byId(id);
        let current = select.value;
        select.addEventListener('change', () => {
            document.body.classList.remove(current);
            document.body.classList.add(select.value);
            current = select.value;
        });
    }

    const dateFormat = new Intl.DateTimeFormat(document.documentElement.lang, {
        year: 'numeric', month: '2-digit', day: '2-digit', timeZone: 'UTC',
    });
    for (const date of document.querySelectorAll('time[datetime]')) {
        date.textContent = dateFormat.format(new Date(date.dateTime));
    }

    const normalTitle = document.title;
    const projectName = title.textContent;
    const setPrintTitle = () => {
        document.title = tr('passport.document_title', { name: projectName });
    };
    window.addEventListener('beforeprint', setPrintTitle);
    window.addEventListener('afterprint', () => { document.title = normalTitle; });
    byId('btnPrint').addEventListener('click', () => {
        setPrintTitle();
        window.print();
    });

    const notes = byId('pPaintNotes');
    const printedNotes = byId('pPrintedNotes');
    const recipe = byId('recipeCard');
    function showNotes(text) {
        printedNotes.textContent = text;
        recipe.toggleAttribute('data-empty', !text.trim());
    }
    const originalNotes = JSON.parse(byId('passportNotesData').textContent);
    notes.value = originalNotes;
    showNotes(originalNotes);
    notes.addEventListener('input', () => showNotes(notes.value));

    const hero = byId('heroImg');
    const tag = byId('heroOverlayTag');
    const fallback = byId('fallbackNotice');
    function photoUnavailable() {
        hero.hidden = tag.hidden = true;
        fallback.hidden = false;
    }
    function setPhoto(url, label) {
        tag.textContent = label;
        fallback.hidden = true;
        hero.hidden = tag.hidden = false;
        hero.src = url;
    }
    hero.addEventListener('error', photoUnavailable);
    if (hero.hasAttribute('src') && hero.complete && !hero.naturalWidth) photoUnavailable();
    for (const shot of document.querySelectorAll('[data-photo]')) {
        shot.addEventListener('click', () => setPhoto(shot.dataset.photo, tr('passport.photo_selected')));
    }

    const input = byId('photoInput');
    const choosePhoto = () => input.click();
    byId('btnPhoto').addEventListener('click', choosePhoto);
    byId('heroChangeBtn').addEventListener('click', choosePhoto);
    input.addEventListener('change', () => {
        const file = input.files[0];
        if (!file) return;
        const reader = new FileReader();
        reader.addEventListener('load', () => setPhoto(reader.result, tr('passport.photo_custom')));
        reader.readAsDataURL(file);
    });
})();
