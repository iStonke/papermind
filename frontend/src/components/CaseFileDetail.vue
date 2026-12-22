<template>
  <div ref="detailEl" class="detail" :style="{ '--accent': file?.color || 'currentColor' }" @click.capture="clickOrigin = $event.target">
    <div class="head">
      <v-btn variant="text" size="small" prepend-icon="mdi-arrow-left" @click="emit('back')">Dossiers</v-btn>
    </div>
    <v-progress-linear v-if="loading || overviewLoading" indeterminate color="primary" />
    <div v-if="failure" class="issue" role="alert">{{ failure }}
      <v-btn size="small" variant="text" @click="load">Erneut versuchen</v-btn>
    </div>
    <template v-if="file">
      <header class="hero">
        <v-icon class="watermark" :icon="file.icon" aria-hidden="true" />
        <span class="symbol"><v-icon :icon="file.icon" size="32" /></span>
        <div class="hero-text">
          <small>{{ categoryNames.get(file.category) }}</small>
          <div class="hero-title">
            <h1 :title="file.title">{{ file.title }}</h1>
          </div>
          <!-- Die Beschreibung steht an Stelle des Zeitraums; ohne Beschreibung bleibt der Zeitraum. -->
          <div v-if="file.description" class="hero-description">
            <p :id="'case-description-' + fileId" ref="descriptionEl" :class="{ clamped: !descriptionOpen }">{{ file.description }}</p>
            <button v-if="descriptionLong" type="button" class="hero-more" :aria-expanded="descriptionOpen"
              :aria-controls="'case-description-' + fileId" @click="descriptionOpen = !descriptionOpen">
              {{ descriptionOpen ? 'Weniger' : 'Mehr' }}
            </button>
          </div>
          <small v-else>{{ period(file) }}</small>
        </div>
        <div class="hero-actions">
          <v-btn variant="flat" size="small" class="hero-action hero-star" :class="{ favorite: file.is_favorite }"
            :aria-pressed="!!file.is_favorite"
            :aria-label="file.is_favorite ? 'Aus Favoriten entfernen' : 'Als Favorit markieren'"
            :title="file.is_favorite ? 'Aus Favoriten entfernen' : 'Als Favorit markieren'" @click="toggleFavorite">
            <v-icon :icon="file.is_favorite ? 'mdi-star' : 'mdi-star-outline'" size="18" />
          </v-btn>
          <v-btn v-if="categoryNames.size" class="hero-action hero-edit" variant="flat" size="small"
            aria-label="Dossier bearbeiten" title="Dossier bearbeiten" :disabled="saving" @click="emit('edit', file)">
            <v-icon icon="mdi-pencil-outline" size="18" />
          </v-btn>
        </div>
      </header>
      <!-- Die Tab-Zeile trägt zugleich Filter und Aktionen des aktiven Tabs. -->
      <div class="tabbar">
        <nav ref="tabNav" aria-label="Dossierbereiche">
          <button v-for="tab in tabs" :key="tab.key" :aria-pressed="active === tab.key" @click="selectTab(tab.key)">
            {{ tab.title }} <span v-if="tab.count > 0">{{ tab.count }}</span>
          </button>
        </nav>
        <div v-if="tools" class="tab-actions">
          <v-menu v-if="active === 'docs' && documents.length" location="bottom end" :offset="4">
            <template #activator="{ props: menu }">
              <v-btn v-bind="menu" variant="text" size="small" class="tool-filter" :prepend-icon="currentDocView.icon"
                append-icon="mdi-chevron-down" :aria-label="'Ansicht: ' + currentDocView.title" :title="'Ansicht: ' + currentDocView.title">
                <span class="tool-label">{{ currentDocView.title }}</span>
              </v-btn>
            </template>
            <v-list density="compact" class="pm-menu" min-width="200" aria-label="Ansicht">
              <v-list-item v-for="view in docViews" :key="view.value" :title="view.title" :prepend-icon="view.icon"
                :active="docView === view.value" color="primary" @click="setDocView(view.value)" />
            </v-list>
          </v-menu>
          <v-menu v-if="tools.filter" location="bottom end" :offset="4">
            <template #activator="{ props: menu }">
              <v-btn v-bind="menu" variant="text" size="small" class="tool-filter" :class="{ filtered: tools.filter.value !== 'all' }"
                prepend-icon="mdi-filter-variant" append-icon="mdi-chevron-down"
                :aria-label="tools.filter.label + ': ' + tools.filter.current" :title="tools.filter.label + ': ' + tools.filter.current">
                <span class="tool-label">{{ tools.filter.current }}</span>
              </v-btn>
            </template>
            <v-list density="compact" class="pm-menu" min-width="200" :aria-label="tools.filter.label">
              <v-list-item v-for="choice in tools.filter.choices" :key="choice.value" :title="choice.title"
                :active="choice.value === tools.filter.value" color="primary" @click="tools.filter.set(choice.value)">
                <template #append><span class="tool-count">{{ choice.count }}</span></template>
              </v-list-item>
            </v-list>
          </v-menu>
          <v-btn v-if="active === 'timeline'" :icon="ascending ? 'mdi-arrow-up' : 'mdi-arrow-down'" size="small" variant="text"
            :aria-label="ascending ? 'Neueste zuerst' : 'Älteste zuerst'" :title="ascending ? 'Neueste zuerst' : 'Älteste zuerst'"
            @click="ascending = !ascending" />
          <v-btn v-if="active === 'notes'" variant="text" size="small" prepend-icon="mdi-note-plus-outline"
            aria-label="Neue Notiz" title="Neue Notiz" :loading="creatingNote"
            @click="newNote"><span class="tool-label">Neue Notiz</span></v-btn>
          <v-btn :id="active === 'timeline' ? timelineEventTriggerId : undefined"
            :aria-expanded="active === 'timeline' ? timelineEventOpen : undefined"
            variant="tonal" color="primary" size="small" prepend-icon="mdi-plus" :aria-label="tools.action.label"
            :title="tools.action.label" @click="tools.action.run()"><span class="tool-label">{{ tools.action.short }}</span></v-btn>
        </div>
        <div v-if="showNoteSuggestionsPanel" class="tab-actions">
          <v-btn ref="noteSuggestionsButton" variant="text" size="small" prepend-icon="mdi-note-search-outline"
            aria-label="Passende Notizen" title="Passende Notizen" aria-haspopup="dialog"
            :aria-expanded="noteSuggestionsOpen" @click="noteSuggestionsOpen = true">
            <span class="tool-label">Passende Notizen</span>
          </v-btn>
        </div>
      </div>
      <div v-if="active === 'timeline' && !showStart" class="timeline-toolbar-form">
        <CaseFileEntryForm v-model="inlineEventDraft" v-bind="inlineEventForm" :open="timelineEventOpen"
          event @save="saveInlineEvent" @cancel="closeInlineEvent" />
      </div>
      <!-- Breit: Liste links, feste Lese-Spalte rechts (außer in Überblick, Fakten und Beteiligte). -->
      <div class="content" :class="{ docked }">
      <div :key="active" class="scroll" :aria-busy="overviewLoading || undefined">
        <section v-if="showStart" class="welcome">
          <h2>{{ startPage.title }}</h2>
          <p v-if="startPage.text" class="welcome-text">{{ startPage.text }}</p>
          <CaseFileFactsProgress v-if="startPage.progress" :progress="startPage.progress" class="welcome-progress" />
          <div v-if="startPage.actions.length" class="starters" :style="{ '--columns': startPage.actions.length }">
            <button v-for="item in startPage.actions" :key="item.title"
              v-bind="starterTriggerAttributes.get(item)"
              :disabled="item === noteAction && creatingNote"
              @click="item.run()">
              <span class="art"><v-icon :icon="item.icon" size="32" /></span>
              <strong>{{ item.title }}</strong>
              <small>{{ item.hint }}</small>
              <v-progress-circular v-if="item.busy || (item === noteAction && creatingNote)"
                indeterminate size="18" width="2" class="starter-busy" />
            </button>
          </div>
          <div v-if="active === 'overview' || active === 'timeline'" class="welcome-entry">
            <CaseFileEntryForm v-model="inlineEventDraft" v-bind="inlineEventForm"
              :open="active === 'overview' ? overviewEventOpen : timelineEventOpen" event
              @save="saveInlineEvent" @cancel="closeInlineEvent" />
            <CaseFileEntryForm v-if="active === 'overview'" v-model="overviewNoteDraft" v-bind="overviewNoteForm"
              @save="saveOverviewNote" @cancel="closeOverviewNote" />
          </div>
        </section>
        <div v-else-if="active === 'overview'" v-show="!overviewLoading" class="overview">
          <div class="main">
            <CaseFileStatus :state="summary" :generating="summaryGenerating" :load-error="summaryError"
              :generation-error="summaryGenerationError" :highlights="briefingValues" @reload="loadSummary"
              @generate="generateSummary" @cancel="cancelSummaryGeneration" @open-value="inspectFact" />
            <template v-if="gallery.length">
              <div class="bar">
                <h2>{{ gallery.length === 1 ? 'Dokument' : 'Neueste Dokumente' }}</h2>
                <v-btn v-if="documents.length > gallery.length" variant="text" size="small" @click="selectTab('docs')">Alle anzeigen</v-btn>
                <v-btn variant="tonal" size="small" prepend-icon="mdi-plus" @click="pick('document')">Zuordnen</v-btn>
              </div>
              <CaseFileShowcase :documents="gallery" show-sender @open="inspect" />
            </template>
            <div v-if="recent.length" class="bar">
              <h2>Letzte Ereignisse</h2>
              <v-btn variant="text" size="small" @click="selectTab('timeline')">Zur Chronologie</v-btn>
            </div>
            <button v-for="row in recent" :key="row.id" class="line" @click="inspect(row)">
              <v-icon size="18">{{ row.document_id ? 'mdi-file-document-outline' : 'mdi-calendar-outline' }}</v-icon>
              <b>{{ docTitle(row) }}</b><small>{{ dateLabel(row.day) }}</small>
            </button>
            <template v-if="notes.length">
              <div class="bar"><h2>Notizen</h2></div>
              <div class="overview-notes">
                <button v-for="note in notes.slice(0,3)" :key="note.id" class="line" @click="inspect(note)">
                  <v-icon size="18">mdi-note-outline</v-icon><b>{{ note.title }}</b>
                </button>
              </div>
            </template>
            <div v-if="!history.length && !notes.length" class="bar">
              <v-btn variant="tonal" prepend-icon="mdi-plus" @click="pick('document')">Dokument zuordnen</v-btn>
            </div>
          </div>
          <aside>
            <div class="bar"><h2>Beteiligte</h2>
              <v-btn icon="mdi-plus" aria-label="Beteiligte hinzufügen" variant="text" size="small" @click="pick('correspondent')" />
            </div>
            <button v-for="person in people.slice(0,4)" :key="person.id" class="line" @click="selectTab('people')">
              <span class="avatar" aria-hidden="true">{{ initials(person.title) }}</span>
              <b>{{ person.title }}</b><small>{{ person.role || (person.documents.length ? person.documents.length + ' PDF' : '') }}</small>
            </button>
            <div class="tools">
              <button v-if="!gallery.length && (history.length || notes.length)" @click="pick('document')"><v-icon>mdi-file-document-outline</v-icon>Dokument zuordnen</button>
              <button :id="overviewEventTriggerId" type="button" :aria-expanded="overviewEventOpen" @click="overviewEventAction.run()">
                <v-icon>mdi-calendar-outline</v-icon>Ereignis anlegen
              </button>
              <CaseFileEntryForm v-model="inlineEventDraft" v-bind="inlineEventForm" :open="overviewEventOpen"
                event @save="saveInlineEvent" @cancel="closeInlineEvent" />
              <button :id="overviewNoteTriggerId" type="button" :aria-expanded="overviewNoteOpen" @click="toggleOverviewNote">
                <v-icon>mdi-note-plus-outline</v-icon>Neue Notiz
              </button>
              <CaseFileEntryForm v-model="overviewNoteDraft" v-bind="overviewNoteForm" @save="saveOverviewNote" @cancel="closeOverviewNote" />
              <button @click="emit('edit', file, { automation: true, addRule: true })"><v-icon>mdi-auto-fix</v-icon>Regel hinzufügen</button>
            </div>
          </aside>
        </div>
        <template v-else-if="active === 'timeline'">
          <!-- Eine durchgehende Achse über alle Jahre; sie wächst beim Öffnen und beim Scrollen. -->
          <div v-if="years.length" v-timeline-grow="kind + ascending" class="track">
            <span data-grow-line class="track-line" aria-hidden="true" />
            <template v-for="[year, entries] in years" :key="year">
              <h2 data-grow class="year"><span data-grow-node class="year-node" aria-hidden="true" />{{ year }}</h2>
              <template v-for="(row, index) in entries" :key="row.kind + row.id">
                <h3 data-grow v-if="row.day && row.day.slice(0, 7) !== entries[index - 1]?.day.slice(0, 7)">{{ month.format(new Date(row.day + 'T12:00:00')) }}</h3>
                <article data-grow class="row point" :class="{ event: !row.document_id, previewed: isPreviewed(row) }">
                  <span data-grow-node class="marker"><v-icon size="16">{{ row.document_id ? 'mdi-file-document-outline' : 'mdi-calendar-outline' }}</v-icon></span>
                  <button :id="row.document_id ? undefined : 'case-event-entry-' + row.id"
                    :aria-expanded="row.document_id ? undefined : inlineEventTarget?.key === row.id"
                    type="button" class="body entry" @click="openTimelineEntry(row, $event)">
                    <CaseFilePaper v-if="row.document_id" :id="row.document_id" />
                    <small>{{ dateLabel(row.day) }} · {{ row.document_id ? row.sender || 'Dokument' : 'Ereignis' }}</small>
                    <b>{{ docTitle(row) }}</b><p v-if="row.body">{{ row.body }}</p>
                  </button>
                  <v-btn v-if="!row.document_id" variant="text" size="small" icon="mdi-delete-outline" aria-label="Ereignis löschen" @click="unlink(row)" />
                  <v-btn variant="text" size="small" :icon="row.document_id ? 'mdi-eye' : 'mdi-pencil-outline'"
                    :id="row.document_id ? undefined : 'case-event-edit-' + row.id"
                    :aria-expanded="row.document_id ? undefined : inlineEventTarget?.key === row.id"
                    :aria-label="row.document_id ? 'PDF öffnen' : 'Ereignis bearbeiten'" @click="openTimelineEntry(row, $event)" />
                </article>
                <CaseFileEntryForm v-if="!row.document_id" v-model="inlineEventDraft" v-bind="inlineEventForm"
                  :open="inlineEventTarget?.key === row.id" event editing @save="saveInlineEvent" @cancel="closeInlineEvent" />
              </template>
            </template>
          </div>
          <div v-else class="welcome">
            <h2>{{ kind === 'event' ? 'Noch keine Ereignisse' : 'Noch keine Dokumente' }}</h2>
            <v-btn v-if="kind === 'document'" variant="tonal" @click="pick('document')">Dokument zuordnen</v-btn>
            <v-btn variant="text" @click="kind = 'all'">Alle Einträge anzeigen</v-btn>
          </div>
        </template>
        <div v-else-if="active === 'facts'" class="facts-tab" :class="{ 'with-sheet': factsSheet }">
          <CaseFileBriefing :state="briefing" :facts="facts" :requesting="briefingRequesting" :sheet-open="factsSheet"
            @generate="requestBriefing" @open="inspectFact" @toggle-sheet="factsSheet = !factsSheet" />
          <!-- Einzelbelege: die Fakten selbst, nur auf Wunsch als Seitenleiste neben dem Briefing. -->
          <aside v-if="factsSheet" class="facts-sheet" aria-label="Alle Einzelbelege">
            <header>
              <h2>Alle Einzelbelege</h2>
              <v-btn icon="mdi-close" variant="text" size="small" aria-label="Einzelbelege schließen" @click="factsSheet = false" />
            </header>
            <CaseFileFacts :file-id="fileId" :data="facts" :loading="factsLoading"
              :failure="factsFailure" :busy="factBusy" :note-busy="factNoteBusy" :evaluating="factsEvaluating"
              @open="inspectFact" @reload="loadFacts" @hide="hideFact" @show="showFact" @retract="retractFact"
              @to-note="factsToNote" @evaluate="evaluateFacts" />
          </aside>
        </div>
        <template v-else>
          <template v-if="active === 'people'">
            <CaseFilePeople :file-id="fileId" :people="people" @open="inspect" @edit-role="editRole" @unlink="unlink"
              @open-profile="emit('open-correspondent', $event)" />
            <p v-if="file.documents_truncated" class="truncated">
              Berücksichtigt sind die neuesten {{ documents.length }} von {{ file.document_count }} Dokumenten.
            </p>
          </template>
          <ul v-else-if="active === 'notes'" class="notes-ws__list case-notes-list">
            <li v-for="note in notes" :key="note.id" class="notes-ws__item"
              :class="{ 'is-active': isPreviewed(note) }">
              <button type="button" class="notes-ws__item-select"
                :aria-current="isPreviewed(note) ? 'true' : undefined" @click="inspect(note)">
                <span class="notes-ws__item-head">
                  <span class="notes-ws__item-title" :class="{ 'is-untitled': !note.title?.trim() }">
                    {{ note.title?.trim() || 'Ohne Titel' }}
                  </span>
                  <time v-if="note.note_created" class="notes-ws__item-date" :datetime="note.note_created">
                    {{ dateLabel(note.note_created) }}
                  </time>
                </span>
                <span class="notes-ws__item-snippet">{{ note.note_text?.trim() || 'Leer' }}</span>
              </button>
              <button type="button" class="notes-ws__item-action" title="Zuordnung lösen" aria-label="Zuordnung lösen" @click="unlink(note)">
                <v-icon size="16">mdi-link-off</v-icon>
              </button>
            </li>
          </ul>
          <template v-else-if="active === 'docs'">
            <!-- Miniaturansicht der Dokumente: große Vorschaubilder im Raster. -->
            <div v-if="docView === 'grid' && shownDocuments.length" class="doc-grid">
              <article v-for="row in shownDocuments" :key="row.id" class="tile"
                :class="{ automatic: row.origin === 'rule', previewed: isPreviewed(row) }" @contextmenu="openRowMenu(row, $event)">
                <button class="tile-open" :aria-label="'PDF öffnen – ' + docTitle(row)" @click="inspect(row)">
                  <CaseFilePaper :id="row.document_id" />
                  <span class="tile-text">
                    <b :title="docTitle(row)">{{ docTitle(row) }}</b>
                    <small><v-icon v-if="row.origin === 'rule'" size="12" class="origin-mark" aria-label="Automatisch zugeordnet"
                      title="Automatisch über die Regeln zugeordnet">mdi-auto-fix</v-icon>{{ [dateLabel(row.document_date), row.sender].filter(Boolean).join(' · ') }}</small>
                  </span>
                </button>
                <v-btn class="tile-menu" icon="mdi-dots-horizontal" variant="flat" size="x-small"
                  :aria-label="'Aktionen für ' + docTitle(row)" @click="openRowMenu(row, $event)" />
              </article>
            </div>
            <article v-for="row in docView === 'list' ? shownDocuments : []" :key="row.id" class="row doc-row"
              :class="{ automatic: row.origin === 'rule', previewed: isPreviewed(row) }"
              @contextmenu="openRowMenu(row, $event)">
              <button :aria-label="'PDF öffnen – ' + docTitle(row)" @click="inspect(row)">
                <CaseFilePaper :id="row.document_id" />
              </button>
              <button class="body" @click="inspect(row)">
                <b>{{ docTitle(row) }}</b>
                <small><v-icon v-if="row.origin === 'rule'" size="13" class="origin-mark" aria-label="Automatisch zugeordnet"
                  title="Automatisch über die Regeln zugeordnet">mdi-auto-fix</v-icon>{{ [dateLabel(row.document_date), row.sender, row.document_type].filter(Boolean).join(' · ') }}</small>
              </button>
              <v-btn icon="mdi-dots-horizontal" variant="text" size="small"
                :aria-label="'Aktionen für ' + docTitle(row)" @click="openRowMenu(row, $event)" />
            </article>
            <div v-if="!shownDocuments.length" class="filter-empty">
              <p>{{ origin === 'rule' ? 'Die Regeln haben noch keine Dokumente gefunden.' : 'Keine manuell zugeordneten Dokumente.' }}</p>
              <v-btn v-if="origin === 'rule'" variant="text" @click="emit('edit', file, { automation: true })">Regeln anpassen</v-btn>
              <v-btn v-else variant="text" @click="pick('document')">Dokument zuordnen</v-btn>
            </div>
            <p v-if="file.documents_truncated" class="truncated">
              Angezeigt werden die neuesten {{ documents.length }} von {{ file.document_count }} Dokumenten.
            </p>
          </template>
        </template>
        <CaseFileSuggestions v-if="showSuggestions && active !== 'notes' && !(docked && active === 'docs')" :file="file"
          :kind="current.kind || 'document'" :saving="saving" @preview="inspect" @assign="assignSuggestion" />
      </div>
      <aside v-if="docked" ref="readerEl" class="reader" :class="{ 'reader--note-editor': noteEditorOpen }" aria-label="Lese-Ansicht">
        <div v-show="!noteEditorOpen" class="facts" :class="{ 'facts--suggestions': hasSuggestionSidebar }">
          <template v-if="!hasSuggestionSidebar">
            <h2 class="facts-title">Auf einen Blick</h2>
            <dl class="facts-metrics">
              <div>
                <dt><v-icon size="17" aria-hidden="true">mdi-file-document-outline</v-icon> Dokumente</dt>
                <dd>{{ documentTotal }}<small v-if="originSplit">{{ originSplit }}</small></dd>
              </div>
              <div>
                <dt><v-icon size="17" aria-hidden="true">mdi-calendar-range</v-icon> Zeitraum</dt>
                <dd>{{ period(file) }}</dd>
              </div>
            </dl>
            <section class="facts-people">
              <div class="facts-people__head">
                <h3>Beteiligte <span v-if="people.length">{{ people.length }}</span></h3>
                <button v-if="people.length" type="button" class="facts-people__link" @click="selectTab('people')">
                  Alle ansehen <v-icon size="16" aria-hidden="true">mdi-chevron-right</v-icon>
                </button>
              </div>
              <ul v-if="people.length">
                <li v-for="person in people.slice(0, 3)" :key="person.id">
                  <span class="avatar" aria-hidden="true">{{ initials(person.title) }}</span>
                  <span class="facts-people__name">
                    <strong>{{ person.title }}</strong>
                    <small v-if="person.role">{{ person.role }}</small>
                  </span>
                </li>
              </ul>
              <p v-else class="facts-people__empty">Noch keine Beteiligten</p>
            </section>
            <section class="facts-automation">
              <div>
                <h3>Automatische Zuordnung</h3>
                <p :class="{ 'is-enabled': file.rules_enabled }">{{ ruleSummary }}</p>
              </div>
              <v-btn variant="tonal" color="primary" size="small" prepend-icon="mdi-plus"
                @click="emit('edit', file, { automation: true, addRule: true })">Regel hinzufügen</v-btn>
            </section>
            <footer v-if="file.updated_at" class="facts-updated">
              <span><v-icon size="16" aria-hidden="true">mdi-clock-outline</v-icon> Zuletzt geändert</span>
              <time :datetime="file.updated_at">{{ new Date(file.updated_at).toLocaleDateString('de-DE') }}</time>
            </footer>
          </template>
          <CaseFileSuggestions v-else-if="showSuggestions" :file="file" :kind="current.kind"
            side :saving="saving" @preview="inspect" @assign="assignSuggestion" />
        </div>
      </aside>
      </div>
    </template>
    <BaseDialog v-if="showNoteSuggestionsPanel" v-model="noteSuggestionsOpen" title="Passende Notizen"
      aria-label="Passende Notizen" side-panel width="min(480px, 100vw)" max-width="100%" :show-footer="false"
      @close="restoreNoteSuggestionsFocus">
      <CaseFileSuggestions :file="file" kind="note" side hide-heading class="note-suggestions-panel"
        :style="{ '--accent': file.color || 'var(--pm-accent)' }" :saving="saving" @assign="assignSuggestion" />
    </BaseDialog>
    <v-menu v-model="rowMenu.open" :target="rowMenu.target" location="bottom end" :offset="4">
      <v-list v-if="rowMenu.row" density="compact" class="pm-menu" min-width="230">
        <v-list-item prepend-icon="mdi-eye" title="PDF öffnen" @click="inspect(rowMenu.row)" />
        <v-list-item v-if="rowMenu.row.origin === 'rule'" prepend-icon="mdi-pin-outline" title="Dauerhaft zuordnen"
          subtitle="Bleibt auch ohne passende Regel" @click="keep(rowMenu.row)" />
        <v-list-item v-if="rowMenu.row.origin !== 'rule'" prepend-icon="mdi-link-off" title="Zuordnung lösen"
          @click="unlink(rowMenu.row)" />
        <v-list-item v-if="rowMenu.row.origin !== 'manual'" prepend-icon="mdi-eye-off-outline" title="Ausschließen"
          subtitle="Nicht mehr automatisch aufnehmen" @click="excludeRow(rowMenu.row)" />
      </v-list>
    </v-menu>
    <BaseDialog v-model="dialog" :title="dialogTitle" :loading="saving" :persistent="saving"
      :primary-text="confirmText" :variant="action === 'remove' ? 'destructive' : 'confirm'"
      :primary-disabled="!valid" :max-width="610" @primary="submit">
      <div class="form">
        <template v-if="action === 'pick'">
          <v-text-field v-model="term" label="Suchen" maxlength="160" prepend-inner-icon="mdi-magnify" variant="outlined" density="compact" hide-details />
          <v-progress-linear v-if="searching" indeterminate />
          <div class="choices">
            <button v-for="choice in choices" :key="choice.id" class="line" :aria-pressed="target?.id === choice.id" @click="target = choice">
              <span class="body"><b>{{ linkKind === 'document' ? formatFilename(choice.title) : choice.title }}</b><small>{{ choice.subtitle }}</small></span>
              <small v-if="choice.day">{{ dateLabel(choice.day) }}</small>
              <v-icon v-if="target?.id === choice.id" size="18">mdi-check-circle-outline</v-icon>
            </button>
            <small v-if="!choices.length && !searching">Keine passenden Einträge verfügbar.</small>
            <v-btn v-if="more" variant="text" :disabled="searching" @click="search(true)">Weitere laden</v-btn>
          </div>
        </template>
        <template v-if="action === 'role'">
          <div class="chosen-contact">
            <span class="avatar" aria-hidden="true">{{ initials(target.title) }}</span>
            <div class="body">
              <b>{{ target.title }}</b>
              <small v-if="target.subtitle">{{ target.subtitle }}</small>
            </div>
          </div>
          <v-text-field v-model="role" label="Rolle im Dossier (optional)" placeholder="z. B. Vermieter"
            maxlength="100" variant="outlined" density="comfortable" :disabled="saving" hide-details />
        </template>
        <template v-if="action === 'event'">
          <v-text-field v-model="draft.title" label="Titel" maxlength="160" variant="outlined" hide-details />
          <v-text-field v-model="draft.occurred_on" label="Datum" type="date" variant="outlined" hide-details />
          <v-textarea v-model="draft.body" label="Beschreibung" rows="5" maxlength="10000" variant="outlined" hide-details />
        </template>
        <p v-if="action === 'remove'">{{ removalMessage }}</p>
        <p v-if="error" role="alert">{{ error }}</p>
      </div>
    </BaseDialog>
    <!-- Vorschau als Fläche über dem Dossier: ←/→ blättern in der Liste, aus der sie geöffnet wurde. -->
    <DocumentPreviewOverlay v-if="file" v-model="previewId" :items="previewItems" :thumbnail="previewThumb" container=".detail"
      :target="miniPreview ? readerEl : null" :hide-page-count="miniPreview" :vertical-keys="docked" :animate-switch="docked"
      compact :expandable="docked" :expanded="previewExpanded" @toggle-expand="previewExpanded = !previewExpanded"
      @closed="previewThumb = null">
      <template v-if="active === 'notes'" #note="{ item, toolbarTarget }">
        <NoteWorkspaceEditor ref="noteEditor" :note-id="item.note_id" :toolbar-target="toolbarTarget" compact list-visible />
      </template>
      <!-- Schlichter Kopf: Herkunft und alle Aktionen liegen im ⋯-Menü. -->
      <template #actions="{ item }">
        <v-menu location="bottom end" :offset="6">
          <template #activator="{ props: menuProps }">
            <button v-bind="menuProps" type="button" class="preview-more" aria-label="Aktionen" title="Aktionen">
              <v-icon size="20">mdi-dots-horizontal</v-icon>
            </button>
          </template>
          <v-list density="compact" class="pm-menu" min-width="240">
            <template v-if="active === 'notes' && item.note_id">
              <v-list-item prepend-icon="mdi-magnify" title="Suchen und ersetzen" :disabled="!noteEditor?.canFindText"
                @click="noteEditor?.openFindBar()" />
              <v-list-item prepend-icon="mdi-undo" title="Rückgängig" :disabled="!noteEditor?.canUndo"
                @click="noteEditor?.undo()" />
              <v-list-item prepend-icon="mdi-redo" title="Wiederholen" :disabled="!noteEditor?.canRedo"
                @click="noteEditor?.redo()" />
              <v-divider />
            </template>
            <v-list-subheader v-else class="preview-origin" :class="'preview-origin--' + previewOrigin(item).tone">
              {{ [previewOrigin(item).label, item.sender].filter(Boolean).join(' · ') }}
            </v-list-subheader>
            <template v-if="item.note_id">
              <v-list-item prepend-icon="mdi-open-in-new" title="Im Notizenbereich öffnen" @click="emit('open-note', item.note_id)" />
              <v-list-item v-if="linkOf(item)" prepend-icon="mdi-link-off" title="Zuordnung lösen" :disabled="saving"
                @click="unlink(linkOf(item))" />
            </template>
            <v-list-item v-else-if="!linkOf(item)" prepend-icon="mdi-plus" title="Diesem Dossier zuordnen" :disabled="saving"
              @click="assignSuggestion({ kind: 'document', id: item.document_id })" />
            <template v-else>
              <v-list-item v-if="linkOf(item).origin === 'rule'" prepend-icon="mdi-pin-outline" title="Dauerhaft zuordnen"
                subtitle="Bleibt auch ohne passende Regel" :disabled="saving" @click="keep(linkOf(item))" />
              <v-list-item v-if="linkOf(item).origin !== 'rule'" prepend-icon="mdi-link-off" title="Zuordnung lösen"
                :disabled="saving" @click="unlink(linkOf(item))" />
              <v-list-item v-if="linkOf(item).origin !== 'manual'" prepend-icon="mdi-eye-off-outline" title="Ausschließen"
                subtitle="Nicht mehr automatisch aufnehmen" :disabled="saving" @click="excludeRow(linkOf(item))" />
            </template>
            <v-list-item v-if="item.document_id" prepend-icon="mdi-open-in-new" title="Im Dokumentbereich öffnen"
              @click="emit('open-document', item.document_id)" />
          </v-list>
        </v-menu>
      </template>
    </DocumentPreviewOverlay>
  </div>
</template>

<script setup>
import { computed, defineAsyncComponent, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { apiGet, apiPost, apiPut, apiDelete } from '../api/client.js';
import { notePreview, useNotesStore } from '../stores/notes.js';
import { dateLabel, filterByOrigin, initials, participants, period, timeline } from '../utils/caseFiles.js';
import { useDocumentTitles } from '../composables/useDocumentTitles.js';
import { factDocuments, factsNoteBody, factsStart } from '../utils/caseFileFacts.js';
import { briefingActive, briefingStart, keyValues } from '../utils/caseFileBriefing.js';
import { useNotifications } from '../stores/notifications.js';
import { useUiStore } from '../stores/ui.js';
import { vTimelineGrow } from '../directives/timelineGrow.js';
import CaseFileSuggestions from './CaseFileSuggestions.vue';
import CaseFileShowcase from './CaseFileShowcase.vue';
import CaseFileStatus from './CaseFileStatus.vue';
import CaseFileEntryForm from './CaseFileEntryForm.vue';
import CaseFileBriefing from './CaseFileBriefing.vue';
import CaseFileFacts from './CaseFileFacts.vue';
import CaseFileFactsProgress from './CaseFileFactsProgress.vue';
import CaseFilePaper from './CaseFilePaper.vue';
import CaseFilePeople from './CaseFilePeople.vue';
import BaseDialog from './BaseDialog.vue';
import DocumentPreviewOverlay from './DocumentPreviewOverlay.vue';

const NoteWorkspaceEditor = defineAsyncComponent(() => import('./notes/NoteWorkspaceEditor.vue'));

const props = defineProps({ fileId: String, categoryNames: Map, revision: Number });
const emit = defineEmits(['edit', 'back', 'updated', 'open-note', 'open-document', 'open-correspondent', 'favorite']);
const route = useRoute();
const router = useRouter();
const noteStore = useNotesStore();
const { notify, notifyError } = useNotifications();
const base = '/api/case-files/' + encodeURIComponent(props.fileId);
// Fakten (Wissensbasis) – früh deklariert, weil die Reiterliste ihre Anzahl braucht.
const facts = ref(null);
const factsLoading = ref(false);
const factsFailure = ref('');
let factsRequest;
const file = ref(null);
const loading = ref(false);
const failure = ref('');
const summary = ref(null);
const summaryLoading = ref(false);
const summaryError = ref('');
const summaryGenerating = ref(false);
const summaryGenerationError = ref('');
let summaryRequest;
let summaryGenerationRequest;
const documents = computed(() => file.value.links.filter(row => row.document_id));
// Dokumenttitel folgen der Einstellung „Dateiendung anzeigen“; Ereignisse und Notizen bleiben unverändert.
const { formatFilename } = useDocumentTitles();
const docTitle = row => (row?.document_id ? formatFilename(row.title) : row?.title);
const notes = computed(() => file.value.links.filter(row => row.note_id));
function syncSavedNote(event) {
  const noteId = event.detail?.noteId;
  if (!noteId) return;
  const row = file.value?.links.find(link => link.note_id === noteId);
  const note = row && noteStore.peek(noteId);
  if (!note) return;
  row.title = note.title?.trim() || 'Ohne Titel';
  row.note_text = notePreview(note.body_json);
}
// Herkunftsfilter, sobald automatische Zuordnungen im Spiel sind.
const origin = ref('all');
const showOriginFilter = computed(() => !!file.value.rules_enabled || documents.value.some(row => row.origin === 'rule'));
const shownDocuments = computed(() => filterByOrigin(documents.value, origin.value));
// Ansicht des Dokumente-Tabs (Liste oder Miniaturen), geräteweit gemerkt.
const DOC_VIEW_KEY = 'pm.caseFiles.docView';
const docViews = [{ value: 'list', title: 'Liste', icon: 'mdi-view-list-outline' },
  { value: 'grid', title: 'Miniaturen', icon: 'mdi-view-grid-outline' }];
const docView = ref(readDocView());
const currentDocView = computed(() => docViews.find(view => view.value === docView.value) || docViews[0]);
function readDocView() {
  try { return localStorage.getItem(DOC_VIEW_KEY) === 'grid' ? 'grid' : 'list'; } catch { return 'list'; }
}
function setDocView(value) {
  docView.value = value;
  try { localStorage.setItem(DOC_VIEW_KEY, value); } catch { /* privater Modus */ }
}
const origins = computed(() => [
  { value: 'all', title: 'Alle', count: documents.value.length },
  { value: 'manual', title: 'Manuell', count: filterByOrigin(documents.value, 'manual').length },
  { value: 'rule', title: 'Automatisch', count: filterByOrigin(documents.value, 'rule').length },
]);
// Filter und Aktionen für die Tab-Zeile; auf Startseiten tragen die Kacheln die Aktionen.
const tools = computed(() => {
  if (!file.value || showStart.value || ['overview', 'facts'].includes(active.value)) return null;
  if (active.value === 'timeline') {
    const counts = { all: history.value.length, event: history.value.filter(row => !row.document_id).length };
    counts.document = counts.all - counts.event;
    return filterTool('Einträge', kind, types.map(choice => ({ ...choice, count: counts[choice.value] })),
      { short: 'Ereignis', label: 'Ereignis hinzufügen', run: timelineEventAction.run });
  }
  const tab = current.value;
  const action = { short: tab.kind === 'correspondent' ? 'Hinzufügen' : 'Zuordnen', label: tab.action, run: () => pick(tab.kind) };
  return active.value === 'docs' && showOriginFilter.value ? filterTool('Herkunft', origin, origins.value, action) : { filter: null, action };
});
function filterTool(label, state, choices, action) {
  const current = choices.find(choice => choice.value === state.value)?.title || choices[0].title;
  return { filter: { label, value: state.value, current, choices, set: value => { state.value = value; } }, action };
}
const rowMenu = ref({ open: false, target: null, row: null });
function openRowMenu(row, event) {
  event.preventDefault();
  // Rechtsklick öffnet am Mauszeiger, der Knopf an sich selbst.
  const target = event.type === 'contextmenu' ? [event.clientX, event.clientY] : event.currentTarget;
  rowMenu.value = { open: true, target, row };
}
async function keep(row) {
  await assignSuggestion({ kind: 'document', id: row.document_id });
}
function excludeRow(row) {
  start('remove', 'Dokument ausschließen?', { ...row, origin: 'rule' });
}
async function toggleFavorite() {
  const value = !file.value.is_favorite;
  // Nur das Feld ändern, nicht das Objekt ersetzen: sonst laden Vorschläge
  // u. a., die auf das Dossier-Objekt hören, sichtbar neu.
  file.value.is_favorite = value;
  emit('favorite', { id: file.value.id, value });
}
const people = computed(() => participants(file.value.links));
const showSuggestions = computed(() => active.value !== 'facts'
  && (active.value !== 'timeline' || (kind.value !== 'event' && documentTotal.value === 0))
  && !(active.value === 'docs' && origin.value === 'rule'));
const empty = computed(() => !!file.value && !file.value.events.length
  && !file.value.links.some(row => row.document_id || row.note_id || row.correspondent_id));
const documentAction = { title: 'Dokument zuordnen', hint: 'Aus dem Archiv auswählen', icon: 'mdi-file-document-outline', run: () => pick('document') };
const timelineEventAction = { title: 'Ereignis festhalten', hint: 'Ein Datum mit Details ergänzen',
  icon: 'mdi-calendar-outline', run: () => toggleInlineEvent('timeline', timelineEventTriggerId) };
const overviewEventAction = { ...timelineEventAction, title: 'Ereignis anlegen',
  run: () => toggleInlineEvent('overview', overviewEventTriggerId) };
const personAction = { title: 'Beteiligte hinzufügen', hint: 'Person oder Organisation wählen', icon: 'mdi-account-group-outline', run: () => pick('correspondent') };
const automationAction = { title: 'Automatisch füllen', hint: 'Passende Dokumente per Regel aufnehmen',
  icon: 'mdi-auto-fix', run: () => emit('edit', file.value, { automation: true }) };
const noteAction = { title: 'Neue Notiz', hint: 'Gedanken und Fakten festhalten', icon: 'mdi-note-plus-outline', run: newNote };
const overviewNoteAction = { ...noteAction, run: toggleOverviewNote };
const startPages = {
  overview: { title: 'Womit möchtest du beginnen?', actions: [documentAction, overviewEventAction, personAction, overviewNoteAction] },
  timeline: { title: 'Wie beginnt deine Chronologie?', actions: [timelineEventAction, documentAction] },
  docs: { title: 'Welche Dokumente gehören dazu?', actions: [documentAction, automationAction] },
  people: { title: 'Wer ist beteiligt?', actions: [personAction, { ...documentAction, hint: 'Korrespondenten automatisch übernehmen' }] },
  notes: { title: 'Was möchtest du festhalten?', actions: [noteAction,
    { title: 'Notiz zuordnen', hint: 'Vorhandene Notiz auswählen', icon: 'mdi-note-outline', run: () => pick('note') }] },
};
const kind = ref('all');
const ascending = ref(false);
const types = [{ value: 'all', title: 'Alle' }, { value: 'event', title: 'Ereignisse' }, { value: 'document', title: 'Dokumente' }];
const history = computed(() => timeline(file.value));
watch(() => file.value && history.value.length, count => { if (!count) kind.value = 'all'; });
const gallery = computed(() => history.value.filter(row => row.document_id).slice(0, 5));
const month = new Intl.DateTimeFormat('de-DE', { month: 'long' });
const recent = computed(() => history.value.filter(row => !row.document_id).slice(0, 5));
const years = computed(() => {
  const groups = new Map();
  for (const row of timeline(file.value, kind.value, ascending.value)) {
    const year = row.day.slice(0, 4) || 'Ohne Datum';
    if (!groups.has(year)) groups.set(year, []);
    groups.get(year).push(row);
  }
  return [...groups];
});
const tabs = computed(() => [
  { key: 'overview', title: 'Überblick' },
  { key: 'timeline', title: 'Chronologie', count: history.value.length },
  { key: 'docs', title: 'Dokumente', kind: 'document', count: file.value?.document_count ?? documents.value.length,
    action: 'Dokument zuordnen' },
  { key: 'people', title: 'Beteiligte', kind: 'correspondent', count: people.value.length,
    action: 'Beteiligte hinzufügen' },
  { key: 'facts', title: 'Fakten', count: facts.value?.facts.filter(fact => !fact.hidden).length || 0 },
  { key: 'notes', title: 'Notizen', kind: 'note', count: notes.value.length,
    action: 'Notiz zuordnen' },
]);
// Der zuletzt gezeigte Tab wird je Dossier im Browser gemerkt; die
// Standardansicht „Zuletzt“ (default_view 'last') öffnet ihn wieder.
const LAST_TAB_KEY = 'pm.caseFiles.lastTab';
function readLastTabs() {
  try { return JSON.parse(localStorage.getItem(LAST_TAB_KEY) || '{}') || {}; } catch { return {}; }
}
const lastTab = readLastTabs()[props.fileId] || null;
// Ohne ausdrücklichen Tab öffnet das Dossier in seiner Standardansicht.
const current = computed(() => {
  const preferred = file.value?.default_view === 'last' ? lastTab : file.value?.default_view;
  return tabs.value.find(tab => tab.key === (route.query.tab || preferred)) || tabs.value[0];
});
const active = computed(() => current.value.key);
// Die Beschreibung steht im Kopf, gekürzt auf zwei Zeilen; „Mehr“ nur bei Überlänge.
const descriptionEl = ref(null);
const descriptionOpen = ref(false);
const descriptionLong = ref(false);
let descriptionObserver;
function measureDescription() {
  const el = descriptionEl.value;
  if (!el || descriptionOpen.value) return;
  descriptionLong.value = el.scrollHeight > el.clientHeight + 1;
}
watch(descriptionEl, el => {
  descriptionObserver?.disconnect();
  if (!el) { descriptionLong.value = false; return; }
  descriptionObserver ??= new ResizeObserver(measureDescription);
  descriptionObserver.observe(el);
  measureDescription();
});
watch(() => file.value?.description, async () => { await nextTick(); measureDescription(); });
onBeforeUnmount(() => descriptionObserver?.disconnect());
watch(() => file.value && active.value, key => {
  if (!key) return;
  const stored = readLastTabs();
  if (stored[props.fileId] === key) return;
  stored[props.fileId] = key;
  try { localStorage.setItem(LAST_TAB_KEY, JSON.stringify(stored)); } catch { /* privater Modus */ }
});
const startPage = computed(() => {
  // Mit aktiven Regeln ohne Treffer zeigt die Dokumentseite, wie es weitergeht.
  if (active.value === 'docs' && file.value?.rules_enabled) {
    return { title: 'Noch erfüllt kein Dokument die Regeln', actions: [
      { ...automationAction, title: 'Regeln anpassen', hint: 'Bedingungen prüfen oder erweitern' }, documentAction] };
  }
  if (active.value === 'facts') return briefingStartPage.value || factsStartPage.value;
  return startPages[active.value];
});
const uiStore = useUiStore();
// Leerer Fakten-Reiter: dieselbe Startseite wie die anderen Reiter; Karten je nach Stand der Auswertung.
const factsStartPage = computed(() => {
  const page = factsStart(facts.value);
  const run = {
    documents: () => pick('document'),
    automation: automationAction.run,
    evaluate: evaluateFacts,
  };
  return { ...page, actions: page.actions.map(item => ({ ...item, busy: item.key === 'evaluate' && factsEvaluating.value,
    run: run[item.key] || (() => uiStore.openSettings(item.category)) })) };
});
// In schmaler Ansicht scrollt die Tab-Liste; der aktive Tab bleibt sichtbar.
const tabNav = ref(null);
watch(() => file.value && active.value, async () => {
  await nextTick();
  tabNav.value?.querySelector('[aria-pressed=true]')?.scrollIntoView({ block: 'nearest', inline: 'nearest' });
}, { immediate: true });
const showStart = computed(() => {
  if (active.value === 'facts') {
    return !!facts.value && !factsFailure.value && (!facts.value.facts.length || (!!briefingStartPage.value && !factsSheet.value));
  }
  return active.value === 'overview' ? empty.value : !current.value.count;
});
const overviewLoading = computed(() => summaryLoading.value && !summary.value && !!file.value &&
  active.value === 'overview' && !showStart.value);
function selectTab(tab) {
  router.replace({ query: { ...route.query, tab } });
}
async function loadSummary() {
  summaryRequest?.abort();
  const controller = new AbortController();
  summaryRequest = controller;
  summaryLoading.value = true;
  summaryError.value = '';
  try {
    const data = await apiGet(base + '/summary', { signal: controller.signal, timeoutMs: 10000 });
    if (!controller.signal.aborted) summary.value = data;
  } catch {
    if (!controller.signal.aborted) summaryError.value = 'Der Stand der Dinge konnte nicht geladen werden.';
  } finally {
    if (summaryRequest === controller) {
      summaryLoading.value = false;
      summaryRequest = null;
    }
  }
}
async function generateSummary() {
  if (summaryGenerating.value) return;
  const controller = new AbortController();
  summaryGenerationRequest = controller;
  summaryGenerating.value = true;
  summaryGenerationError.value = '';
  try {
    const data = await apiPost(base + '/summary', {}, { signal: controller.signal });
    if (controller.signal.aborted) return;
    summaryRequest?.abort();
    summary.value = data;
    summaryError.value = '';
  } catch (error) {
    if (!controller.signal.aborted) summaryGenerationError.value = error.message || 'Der Stand der Dinge konnte nicht erstellt werden.';
  } finally {
    if (summaryGenerationRequest === controller) {
      summaryGenerating.value = false;
      summaryGenerationRequest = null;
    }
  }
}
// Der Server kann die bereits gestartete Erstellung trotzdem fertigstellen.
function cancelSummaryGeneration() {
  summaryGenerationRequest?.abort();
  summaryGenerationRequest = null;
  summaryGenerating.value = false;
}
let request;
async function load() {
  request?.abort();
  const controller = new AbortController();
  request = controller;
  loading.value = true;
  failure.value = '';
  void loadSummary();
  try {
    const data = await apiGet(base, { signal: controller.signal });
    if (controller.signal.aborted) return;
    file.value = data;
    emit('updated', data);
  } catch (e) {
    if (!controller.signal.aborted) failure.value = e.message;
  } finally {
    if (!controller.signal.aborted) loading.value = false;
  }
}
watch(() => props.revision, load, { immediate: true });
onBeforeUnmount(() => {
  request?.abort(); summaryRequest?.abort(); summaryGenerationRequest?.abort();
  searchController?.abort(); factsRequest?.abort(); clearTimeout(factsPoll);
  briefingRequest?.abort(); clearTimeout(briefingPoll);
});

// ── Fakten ──────────────────────────────────────────────────────────────────
// Belegte Zitate aus der Wissensbasis; geladen mit dem Dossier, damit der Reiter
// seine Anzahl zeigt. Ändern sich die Dokumente, ändert sich auch die Revision.
async function loadFacts() {
  factsRequest?.abort();
  const controller = new AbortController();
  factsRequest = controller;
  factsLoading.value = true;
  factsFailure.value = '';
  try {
    const data = await apiGet(base + '/facts', { signal: controller.signal });
    if (!controller.signal.aborted) facts.value = data;
  } catch (e) {
    if (!controller.signal.aborted) factsFailure.value = e.message || 'Die Fakten konnten nicht geladen werden.';
  } finally {
    if (factsRequest === controller) factsLoading.value = false;
  }
}
watch(() => file.value ? props.revision + ':' + file.value.document_count : '', key => {
  if (key) { loadFacts(); loadBriefing(); }
}, { immediate: true });

// ── Briefing ────────────────────────────────────────────────────────────────
// Die lokale KI schreibt aus den Fakten Kernsatz und Themen – immer im Hintergrund-Worker.
// „Jetzt auswerten“ fordert nur an; solange ein Durchgang wartet oder läuft, fragt die
// Seite alle 1,5 s nach dem Stand (Zwischenstand, Stufe, Fehler).
const BRIEFING_POLL_MS = 1500;
const briefing = ref(null);
const briefingRequesting = ref(false);
// Geprüfte Kernwerte des Briefings für die Karte „Stand der Dinge“.
const briefingValues = computed(() => keyValues(briefing.value));
const factsSheet = ref(false);
// Fakten da, Briefing noch nicht: Startseite wie in den anderen Reitern.
const briefingStartPage = computed(() => {
  const page = facts.value?.facts.length ? briefingStart(briefing.value, facts.value.facts.filter(fact => !fact.hidden).length) : null;
  if (!page) return null;
  const run = { generate: requestBriefing, sheet: () => { factsSheet.value = true; } };
  return { ...page, actions: page.actions.map(item => ({ ...item, busy: item.key === 'generate' && briefingRequesting.value,
    run: run[item.key] })) };
});
let briefingRequest;
let briefingPoll;
async function loadBriefing() {
  briefingRequest?.abort();
  const controller = new AbortController();
  briefingRequest = controller;
  try {
    const data = await apiGet(base + '/briefing', { signal: controller.signal });
    if (!controller.signal.aborted) briefing.value = data;
  } catch {
    // Ohne Briefing bleibt der Reiter nutzbar; die Einzelbelege laden getrennt.
  }
}
async function requestBriefing() {
  if (briefingRequesting.value) return;
  briefingRequesting.value = true;
  try {
    briefing.value = await apiPost(base + '/briefing', {});
    // Offene Dokumente gehen dabei in „Fakten entnehmen“; deren Fortschritt kommt mit den Fakten.
    void loadFacts();
  } catch (e) {
    notifyError(e, 'Das Briefing konnte nicht angefordert werden.');
  } finally {
    briefingRequesting.value = false;
  }
}
watch(() => briefing.value?.status, (status, before) => {
  clearTimeout(briefingPoll);
  if (briefingActive(briefing.value)) briefingPoll = setTimeout(pollBriefing, BRIEFING_POLL_MS);
  // Fertig: Fakten neu laden (Entnahme ist abgeschlossen, Zähler stimmen wieder).
  if (before && ['requested', 'running'].includes(before) && !briefingActive(briefing.value)) void loadFacts();
});
function pollBriefing() {
  if (document.hidden) {
    briefingPoll = setTimeout(pollBriefing, BRIEFING_POLL_MS * 4);
    return;
  }
  loadBriefing().finally(() => {
    clearTimeout(briefingPoll);
    if (briefingActive(briefing.value)) briefingPoll = setTimeout(pollBriefing, BRIEFING_POLL_MS);
  });
}
// Ein Klick auf den Beleg öffnet das Dokument auf der Seite des Zitats; ←/→ blättern durch die Belege.
const factFocus = ref(null);
function inspectFact(row) {
  factFocus.value = row;
  inspect(row);
}
// Ausblenden, Melden und Übernehmen antworten mit dem neuen Stand der Fakten.
const factBusy = ref('');
const factNoteBusy = ref(false);
async function factAction(fact, run, fallback) {
  factBusy.value = fact.key;
  try {
    facts.value = await run();
    void loadBriefing();
    return true;
  } catch (e) {
    notifyError(e, fallback);
    return false;
  } finally {
    factBusy.value = '';
  }
}
async function hideFact(fact) {
  const done = await factAction(fact, () => apiPost(base + '/facts/hidden', { key: fact.key }), 'Der Fakt konnte nicht ausgeblendet werden.');
  if (done) {
    notify({ type: 'info', critical: true, message: 'Fakt in diesem Dossier ausgeblendet.', timeoutMs: 6000,
      action: { label: 'Rückgängig', onClick: () => showFact(fact) } });
  }
}
function showFact(fact) {
  return factAction(fact, () => apiDelete(base + '/facts/hidden/' + encodeURIComponent(fact.key)),
    'Der Fakt konnte nicht wieder eingeblendet werden.');
}
async function retractFact(fact, done) {
  if (await factAction(fact, () => apiPost(base + '/facts/retract', { key: fact.key }), 'Der Fakt konnte nicht gemeldet werden.')) done?.();
}
/** Ausgewählte Fakten als Zitat-Blöcke in eine neue, mit dem Dossier verknüpfte Notiz; danach öffnen. */
async function factsToNote(facts) {
  factNoteBusy.value = true;
  let note = null;
  try {
    note = await noteStore.create({ title: 'Fakten · ' + file.value.title, body_json: factsNoteBody(facts) });
    await apiPost(base + '/links', { kind: 'note', target_id: note.id });
    await load();
    emit('open-note', note.id);
  } catch (e) {
    notifyError(e, note ? 'Die Notiz wurde angelegt, aber nicht mit dem Dossier verknüpft.' : 'Die Notiz konnte nicht angelegt werden.');
  } finally {
    factNoteBusy.value = false;
  }
}
/** „Jetzt auswerten“: offene Dokumente des Dossiers vorn in den Lauf „Fakten entnehmen“ stellen. */
const factsEvaluating = ref(false);
async function evaluateFacts() {
  if (factsEvaluating.value) return;
  factsEvaluating.value = true;
  try {
    const data = await apiPost(base + '/facts/evaluate');
    facts.value = data;
    const queued = data.queued || 0;
    notify({ type: 'info', timeoutMs: 6000, message: queued
      ? `${queued === 1 ? '1 Dokument wird' : queued + ' Dokumente werden'} ausgewertet, sobald der Hintergrund frei ist.`
      : 'Die Dokumente sind bereits zur Auswertung angefordert.' });
  } catch (e) {
    notifyError(e, 'Die Auswertung konnte nicht angefordert werden.');
  } finally {
    factsEvaluating.value = false;
  }
}
// Solange angeforderte Dokumente warten, die Fakten alle 20 s still nachladen.
const FACTS_POLL_MS = 20000;
let factsPoll;
watch(() => facts.value?.coverage?.requested || 0, requested => {
  clearTimeout(factsPoll);
  if (requested > 0) factsPoll = setTimeout(pollFacts, FACTS_POLL_MS);
});
function pollFacts() {
  if (document.hidden || factsLoading.value) {
    factsPoll = setTimeout(pollFacts, FACTS_POLL_MS);
    return;
  }
  loadFacts().finally(() => {
    clearTimeout(factsPoll);
    if (facts.value?.coverage?.requested) factsPoll = setTimeout(pollFacts, FACTS_POLL_MS);
  });
}
const factRows = computed(() => factDocuments(facts.value?.facts || [])
  .map(row => row.document_id === factFocus.value?.document_id ? { ...row, page: factFocus.value.page } : row));

const action = ref('');
const dialog = ref(false);
const dialogTitle = ref('');
const target = ref(null);
const draft = ref({});
const overviewEventTriggerId = 'case-event-trigger-' + props.fileId;
const timelineEventTriggerId = 'case-timeline-event-trigger-' + props.fileId;
const inlineEventDraft = ref(createEventDraft());
const inlineEventTarget = ref(null);
const inlineEventForm = reactive({ saving: false, error: '' });
const overviewEventOpen = computed(() => inlineEventTarget.value?.key === 'overview');
const timelineEventOpen = computed(() => inlineEventTarget.value?.key === 'timeline');
const overviewNoteTriggerId = 'case-note-trigger-' + props.fileId;
const overviewNoteOpen = ref(false);
const starterTriggerAttributes = computed(() => new Map([
  [overviewEventAction, { id: overviewEventTriggerId, 'aria-expanded': overviewEventOpen.value }],
  [timelineEventAction, { id: timelineEventTriggerId, 'aria-expanded': timelineEventOpen.value }],
  [overviewNoteAction, { id: overviewNoteTriggerId, 'aria-expanded': overviewNoteOpen.value }],
]));
const overviewNoteDraft = ref({ title: '', body: '' });
const overviewNoteSaving = ref(false);
const overviewNoteError = ref('');
const overviewNoteId = ref(null);
const overviewNoteForm = computed(() => ({
  open: overviewNoteOpen.value,
  saving: overviewNoteSaving.value,
  error: overviewNoteError.value,
  created: !!overviewNoteId.value,
}));
const role = ref('');
const saving = ref(false);
const error = ref('');
const linkKind = ref('');
const choices = ref([]);
const term = ref('');
const more = ref(false);
const searching = ref(false);
const confirmText = computed(() => {
  if (action.value === 'remove') {
    if (target.value?.occurred_on) return 'Löschen';
    return target.value?.origin === 'rule' ? 'Ausschließen' : 'Zuordnung lösen';
  }
  if (action.value === 'pick') return 'Zuordnen';
  return 'Speichern';
});
const removalMessage = computed(() => {
  const row = target.value;
  if (row.occurred_on) return '„' + row.title + '“ wird aus der Chronologie gelöscht.';
  const name = docTitle(row);
  if (row.correspondent_id) return 'Die manuelle Zuordnung und die Rolle werden entfernt. Beteiligte aus verknüpften Dokumenten bleiben sichtbar.';
  if (row.origin === 'rule') return '„' + name + '“ wurde automatisch zugeordnet. Es wird aus diesem Dossier ausgeschlossen und auch künftig nicht mehr automatisch aufgenommen. Das Original bleibt erhalten.';
  if (row.origin === 'both') return 'Die manuelle Zuordnung von „' + name + '“ wird gelöst. Das Dokument bleibt über die automatische Zuordnung im Dossier.';
  return 'Die Zuordnung von „' + name + '“ wird gelöst. Das Original bleibt erhalten.';
});
const valid = computed(() => {
  if (action.value === 'event') return !!draft.value.title?.trim() && !!draft.value.occurred_on;
  return !!target.value;
});
function start(type, title, row = null) {
  error.value = '';
  action.value = type;
  dialogTitle.value = title;
  target.value = row;
  dialog.value = true;
}
// ── Vorschau ───────────────────────────────────────────────────────────────
// Die Vorschau blättert in der Liste, aus der sie geöffnet wurde; sie bleibt
// reaktiv, damit gelöste oder ausgeschlossene Dokumente herausfallen.
const previewId = ref(null);
const previewSource = ref(null);
const previewThumb = ref(null);
const noteEditor = ref(null);
const pendingNoteFocus = ref(null);
const creatingNote = ref(false);
let pendingNewNote = null;
watch([noteEditor, previewId, pendingNoteFocus], ([editor, selected, newNoteId]) => {
  if (!editor?.focusEditorBody || !newNoteId || selected !== 'note:' + newNoteId) return;
  pendingNoteFocus.value = null;
  void editor.focusEditorBody();
}, { flush: 'post' });
let clickOrigin = null;
const previewKey = item => item.document_id || item.key;
function previewItem(row) {
  if (!row.document_id) {
    return { key: 'note:' + row.note_id, note_id: row.note_id, title: row.title, text: row.note_text || '', document_date: row.note_created || null };
  }
  return { document_id: row.document_id, title: row.title, document_type: row.document_type,
    document_date: row.document_date || row.day || null, sender: row.sender || '', page: row.page || null };
}
function previewRows(source) {
  if (source.rows) return source.rows;
  if (source.notes) return notes.value;
  if (source.tab === 'timeline') return years.value.flatMap(([, entries]) => entries).filter(row => row.document_id);
  if (source.tab === 'docs') return shownDocuments.value;
  if (source.tab === 'people') return people.value.flatMap(person => person.documents);
  if (source.tab === 'facts') return factRows.value;
  return history.value.filter(row => row.document_id);
}
const previewItems = computed(() => {
  if (!previewSource.value || !file.value) return [];
  const seen = new Set();
  return previewRows(previewSource.value).map(previewItem).filter(item => !seen.has(previewKey(item)) && seen.add(previewKey(item)));
});
// Fällt das gezeigte Dokument heraus (gelöst, ausgeschlossen), rückt das nächste nach.
watch(previewItems, (next, previous = []) => {
  if (!previewId.value || next.some(item => previewKey(item) === previewId.value)) return;
  const at = previous.findIndex(item => previewKey(item) === previewId.value);
  const neighbour = next[Math.min(Math.max(at, 0), next.length - 1)];
  previewId.value = neighbour ? previewKey(neighbour) : null;
});
function linkOf(item) {
  return item.note_id ? notes.value.find(row => row.note_id === item.note_id) : documents.value.find(row => row.document_id === item.document_id);
}
function previewOrigin(item) {
  if (item.note_id) return { label: 'Notiz', tone: 'note' };
  const link = linkOf(item);
  if (!link) return { label: 'Vorschlag', tone: 'suggestion' };
  if (link.origin === 'rule') return { label: 'Automatisch zugeordnet', tone: 'rule' };
  return { label: link.origin === 'both' ? 'Manuell und automatisch' : 'Manuell zugeordnet', tone: 'manual' };
}
/** Vorschaubild unter dem Klick, aus dem das Blatt beim Öffnen herauswächst. */
function thumbnailNear(element) {
  for (let node = element, depth = 0; node && depth < 5; node = node.parentElement, depth += 1) {
    if (node.classList?.contains('detail')) break;
    const paper = node.classList?.contains('paper') ? node : node.querySelector?.('.paper, .cdg-doc__page');
    if (paper) return paper;
  }
  return null;
}
function inspect(row, suggestions) {
  if (!row.document_id && !row.note_id) return editEvent(row);
  const source = suggestions ? { rows: suggestions } : row.document_id ? { tab: active.value } : { notes: true };
  previewSource.value = source;
  // Stammt das Dokument nicht aus der Liste des Tabs (z. B. Notiz im Überblick), genügt es allein.
  if (!previewRows(source).some(entry => previewKey(previewItem(entry)) === previewKey(previewItem(row)))) previewSource.value = { rows: [row] };
  previewThumb.value = thumbnailNear(clickOrigin);
  previewId.value = previewKey(previewItem(row));
}
function isPreviewed(row) {
  return docked.value && !!previewId.value && (row.document_id || row.note_id) && previewKey(previewItem(row)) === previewId.value;
}

// ── Lese-Spalte ─────────────────────────────────────────────────────────────
// Ab dieser Breite des Dossierbereichs steht die Vorschau fest rechts neben der Liste.
const DOCKED_MIN_WIDTH = 1240;
const detailEl = ref(null);
const readerEl = ref(null);
const wide = ref(false);
let resizeObserver = null;
onMounted(() => {
  window.addEventListener('papermind:note-content-saved', syncSavedNote);
  resizeObserver = new ResizeObserver(([entry]) => { wide.value = entry.contentRect.width >= DOCKED_MIN_WIDTH; });
  if (detailEl.value) resizeObserver.observe(detailEl.value);
});
onBeforeUnmount(() => {
  resizeObserver?.disconnect();
  window.removeEventListener('papermind:note-content-saved', syncSavedNote);
});
// Überblick, Fakten und Beteiligte nutzen die ganze Breite; die Vorschau öffnet dort als Fläche darüber.
const docked = computed(() => wide.value && !!file.value && !['overview', 'facts', 'people'].includes(active.value));
const noteEditorOpen = computed(() => active.value === 'notes' && previewId.value?.startsWith('note:'));
const hasSuggestionSidebar = computed(() => active.value === 'docs' || active.value === 'notes');
const showNoteSuggestionsPanel = computed(() => !!file.value && active.value === 'notes' && !docked.value);
const noteSuggestionsOpen = ref(false);
const noteSuggestionsButton = ref(null);
watch(showNoteSuggestionsPanel, show => { if (!show) noteSuggestionsOpen.value = false; });
async function restoreNoteSuggestionsFocus() {
  await nextTick();
  noteSuggestionsButton.value?.$el.focus();
}
// Vollbild: die Vorschau der Lese-Spalte als große Fläche über dem ganzen Dossier
// (Übergang im DocumentPreviewOverlay). Zurückgesetzt wird erst beim nächsten
// Öffnen: Beim Schließen sprang die ausblendende Fläche sonst per Teleport in
// die Spalte zurück.
const previewExpanded = ref(false);
const miniPreview = computed(() => docked.value && !previewExpanded.value);
watch(previewId, (id, previous) => { if (id && !previous) previewExpanded.value = false; });
// Die Vorschau gehört zu Liste und Darstellung, in der sie geöffnet wurde.
watch(() => file.value ? active.value + '|' + docked.value : '', () => { previewId.value = null; previewExpanded.value = false; });
// Der gezeigte Eintrag bleibt in der Liste sichtbar, auch beim Blättern mit ↑/↓.
watch(previewId, async id => {
  if (!id || !docked.value) return;
  await nextTick();
  detailEl.value?.querySelector('.scroll :is(.previewed, .case-notes-list .is-active)')?.scrollIntoView({ block: 'nearest' });
});
const documentTotal = computed(() => file.value?.document_count ?? documents.value.length);
const originSplit = computed(() => {
  if (!showOriginFilter.value || file.value?.documents_truncated) return '';
  return [
    origins.value[1].count ? origins.value[1].count + ' manuell' : '',
    origins.value[2].count ? origins.value[2].count + ' automatisch' : '',
  ].filter(Boolean).join(' · ');
});
function countRules(group) {
  return (group?.rules || []).reduce((sum, rule) => sum + (rule.type === 'group' ? countRules(rule.group) : 1), 0);
}
const ruleSummary = computed(() => {
  if (!file.value?.rules_enabled) return 'Aus';
  const count = countRules(file.value.rules_json?.group);
  return 'Aktiv · ' + (count === 1 ? '1 Regel' : count + ' Regeln');
});
function createEventDraft(row) {
  const now = new Date();
  const today = new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
  return { title: row?.title || '', body: row?.body || '', occurred_on: row?.occurred_on || today };
}
function editEvent(row) {
  draft.value = createEventDraft(row);
  start('event', row ? 'Ereignis bearbeiten' : 'Neues Ereignis', row);
}
async function saveEvent(event, id) {
  if (id) await apiPut(base + '/events/' + id, event);
  else await apiPost(base + '/events', event);
  if (kind.value === 'document') kind.value = 'all';
}
function openTimelineEntry(row, event) {
  if (row.document_id) inspect(row);
  else toggleInlineEvent(row.id, event.currentTarget.id, row);
}
function toggleInlineEvent(key, triggerId, row) {
  if (inlineEventForm.saving) return;
  if (inlineEventTarget.value?.key === key) {
    closeInlineEvent();
    return;
  }
  inlineEventDraft.value = createEventDraft(row);
  inlineEventForm.error = '';
  inlineEventTarget.value = { key, triggerId, id: row?.id };
}
function closeInlineEvent() {
  if (inlineEventForm.saving || !inlineEventTarget.value) return;
  const { triggerId } = inlineEventTarget.value;
  inlineEventTarget.value = null;
  void focusEntryTrigger(triggerId);
}
async function saveInlineEvent() {
  const event = inlineEventDraft.value;
  const entry = inlineEventTarget.value;
  if (!entry || inlineEventForm.saving || !event.title.trim() || !event.occurred_on) return;
  inlineEventForm.saving = true;
  inlineEventForm.error = '';
  try {
    await saveEvent(event, entry.id);
    inlineEventTarget.value = null;
    await load();
    await focusEntryTrigger(entry.triggerId);
  } catch (e) {
    inlineEventForm.error = e.message || 'Das Ereignis konnte nicht gespeichert werden.';
  } finally {
    inlineEventForm.saving = false;
  }
}
async function focusEntryTrigger(triggerId) {
  await nextTick();
  detailEl.value?.querySelector('#' + CSS.escape(triggerId))?.focus({ preventScroll: true });
}
async function newNote() {
  if (creatingNote.value) return;
  creatingNote.value = true;
  try {
    // Nach einer fehlgeschlagenen Zuordnung dieselbe Notiz erneut verwenden.
    pendingNewNote ||= await noteStore.create();
    const note = pendingNewNote;
    const link = await apiPost(base + '/links', { kind: 'note', target_id: note.id });
    pendingNewNote = null;
    if (!detailEl.value) return;

    let row = notes.value.find(item => item.note_id === note.id);
    if (!row) {
      row = {
        ...link, note_id: note.id, title: note.title?.trim() || 'Ohne Titel',
        note_text: notePreview(note.body_json), note_created: note.created_at, origin: 'manual',
      };
      file.value.links.unshift(row);
    }
    if (active.value === 'notes') {
      previewExpanded.value = false;
      pendingNoteFocus.value = note.id;
      inspect(row);
    }
  } catch (e) {
    if (pendingNewNote) {
      notify({ type: 'error', message: 'Die Notiz wurde angelegt. Über „Neue Notiz“ kannst du die Zuordnung erneut versuchen.' });
    } else {
      notifyError(e, 'Die Notiz konnte nicht angelegt werden.');
    }
  } finally {
    creatingNote.value = false;
  }
}
function createTextNote({ title, body }) {
  const content = body.split('\n').map(text => text
    ? { type: 'paragraph', content: [{ type: 'text', text }] } : { type: 'paragraph' });
  return noteStore.create({ title, body_json: { type: 'doc', content } });
}
function toggleOverviewNote() {
  if (overviewNoteSaving.value) return;
  if (overviewNoteOpen.value) closeOverviewNote();
  else overviewNoteOpen.value = true;
}
async function resetOverviewNote() {
  overviewNoteOpen.value = false;
  overviewNoteDraft.value = { title: '', body: '' };
  overviewNoteError.value = '';
  overviewNoteId.value = null;
  await focusEntryTrigger(overviewNoteTriggerId);
}
function closeOverviewNote() {
  if (!overviewNoteSaving.value) void resetOverviewNote();
}
async function saveOverviewNote() {
  const { title, body } = overviewNoteDraft.value;
  if (overviewNoteSaving.value || !title.trim() || !body.trim()) return;
  overviewNoteSaving.value = true;
  overviewNoteError.value = '';
  try {
    // Nach einer fehlgeschlagenen Zuordnung dieselbe Notiz erneut zuordnen.
    if (!overviewNoteId.value) overviewNoteId.value = (await createTextNote({ title, body })).id;
    await apiPost(base + '/links', { kind: 'note', target_id: overviewNoteId.value });
    overviewNoteOpen.value = false;
    await load();
    await resetOverviewNote();
  } catch (e) {
    overviewNoteError.value = overviewNoteId.value
      ? 'Die Notiz wurde gespeichert. Die Zuordnung ist fehlgeschlagen.'
      : e.message || 'Die Notiz konnte nicht gespeichert werden.';
  } finally {
    overviewNoteSaving.value = false;
  }
}
function editRole(person) {
  role.value = person.role || '';
  linkKind.value = 'correspondent';
  start('role', person.role ? 'Rolle bearbeiten' : 'Rolle hinzufügen', person);
}
function unlink(row) {
  start('remove', row.occurred_on ? 'Ereignis löschen?' : row.origin === 'rule' ? 'Dokument ausschließen?' : 'Zuordnung lösen?', row);
}
function pick(type) {
  linkKind.value = type;
  term.value = '';
  start('pick', tabs.value.find(tab => tab.kind === type).action);
}
let searchController;
watch([dialog, term], ([open], _, cleanup) => {
  if (!open || action.value !== 'pick') return;
  target.value = null;
  choices.value = [];
  more.value = false;
  searching.value = true;
  const timer = setTimeout(() => search(false), term.value ? 200 : 0);
  cleanup(() => { clearTimeout(timer); searchController?.abort(); });
});
async function search(append) {
  const controller = new AbortController();
  searchController = controller;
  const params = new URLSearchParams({ q: term.value || '', offset: append ? choices.value.length : 0 });
  searching.value = true;
  error.value = '';
  try {
    const data = await apiGet(base + '/choices/' + linkKind.value + '?' + params, { signal: controller.signal });
    if (controller.signal.aborted) return;
    choices.value = append ? [...choices.value, ...data.items] : data.items;
    more.value = data.has_more;
  } catch (e) {
    if (!controller.signal.aborted) error.value = e.message;
  } finally {
    if (!controller.signal.aborted) searching.value = false;
  }
}
async function assignSuggestion({ kind, id }) {
  if (saving.value) return;
  saving.value = true;
  try {
    await apiPost(base + '/links', { kind, target_id: id });
    await load();
  } catch (e) {
    failure.value = e.message;
  } finally { saving.value = false; }
}
async function submit() {
  if (saving.value || !valid.value) return;
  saving.value = true;
  error.value = '';
  const row = target.value;
  try {
    if (action.value === 'remove' && row.origin === 'rule') {
      await apiPost(base + '/exclusions', { document_id: row.document_id });
    } else if (action.value === 'remove') {
      await apiDelete(base + (row.occurred_on ? '/events/' : '/links/') + row.id);
    } else if (action.value === 'event') {
      await saveEvent(draft.value, row?.id);
    } else {
      await apiPost(base + '/links', { kind: linkKind.value, target_id: target.value.id, role: action.value === 'role' ? role.value : undefined });
    }
    dialog.value = false;
    await load();
  } catch (e) {
    error.value = e.message;
  } finally { saving.value = false; }
}
</script>

<style scoped src="../theme/noteListRows.css"></style>

<style scoped>
.detail {
  --ink: color-mix(in srgb, var(--accent) 78%, rgb(var(--v-theme-on-surface)));
  --wash: color-mix(in srgb, var(--accent) 10%, transparent);
  --dossier-shimmer-base: color-mix(in srgb, var(--accent) 14%, transparent);
  --dossier-shimmer: linear-gradient(90deg, var(--dossier-shimmer-base) 25%,
    color-mix(in srgb, var(--accent) 30%, transparent) 50%, var(--dossier-shimmer-base) 75%);
  position: relative; display: flex; flex-direction: column; min-height: 0; height: 100%; overflow: hidden;
}
/* Vorschau: Herkunft als kleines Etikett, Aktionen als ruhige Knopfgruppe. */
/* Die Trennpunkte der Kopfzeile gelten nur für deren eigene Angaben. */
.preview-more { display: grid; place-items: center; width: 30px; height: 30px; border-radius: 50%; color: var(--ink); }
.preview-more:hover, .preview-more[aria-expanded="true"] { background: rgba(var(--v-theme-on-surface), .08); }
.preview-origin { font-weight: 600; }
.preview-origin--suggestion { color: rgb(var(--v-theme-primary)); }
.head, .bar, .hero, nav, .row, .line { display: flex; align-items: center; gap: 12px; }
.head { justify-content: space-between; padding: 10px 16px 0; }
.hero { gap: 18px; }
.hero-text { flex: 1; min-width: 0; }
/* Beschreibung als Unterzeile unter dem Titel, schlicht ohne Box. */
.hero-description { max-width: 72ch; }
.hero-description p {
  margin: 0; font-size: .9rem; line-height: 1.5;
  white-space: pre-wrap; overflow-wrap: anywhere;
  color: color-mix(in srgb, rgb(var(--v-theme-on-surface)) 78%, transparent);
}
.hero-description p.clamped { display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; line-clamp: 2; overflow: hidden; }
.hero-more {
  margin-top: 2px; padding: 0; border: 0; background: none; cursor: pointer;
  font-size: .85rem; font-weight: 600; color: color-mix(in srgb, var(--accent) 75%, rgb(var(--v-theme-on-surface)));
}
.hero-more:hover { text-decoration: underline; }
.symbol, .marker { display: grid; place-items: center; color: var(--ink); background: var(--wash); flex: none; }
.symbol { width: 62px; height: 62px; border-radius: 18px; }
h1 { font-size: clamp(1.2rem, 3cqw, 1.65rem); line-height: 1.3; font-weight: 650; margin: 3px 0; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
small { font-size: .8rem; color: var(--muted, rgba(var(--v-theme-on-surface), .68)); }
.tabbar { display: flex; flex: none; gap: 12px; padding: 0 clamp(16px, 3cqw, 40px); border-bottom: 1px solid var(--line); }
.timeline-toolbar-form {
  flex: none; width: min(460px, 100%); margin-inline-start: auto; padding-inline: clamp(16px, 3cqw, 40px);
}
nav { flex: 1 1 auto; min-width: 0; overflow-x: auto; scrollbar-width: thin; gap: 22px; }
.tab-actions { display: flex; flex: none; align-items: center; gap: 4px; }
/* Miniaturansicht im Dokumente-Tab. */
.doc-grid {
  display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 18px 14px;
  max-width: 980px; padding: 16px 0 8px;
}
.tile { position: relative; min-width: 0; }
.tile-open { display: grid; gap: 10px; width: 100%; padding: 8px; border-radius: 12px; text-align: left; }
.tile-open:hover { background: rgba(var(--v-theme-on-surface), .045); }
.tile .paper { width: 100%; border-radius: 6px; transition: transform .16s ease, box-shadow .16s ease; }
.tile-open:hover .paper { transform: translateY(-2px); box-shadow: 0 2px 5px #16213730, 0 10px 22px #16213722; }
.tile-text { min-width: 0; }
.tile-text b {
  display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden;
  font-size: .86rem; font-weight: 600; line-height: 1.3;
}
.tile-text small { display: block; margin-top: 3px; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; color: var(--muted); font-size: .75rem; }
.tile-menu { position: absolute; top: 14px; right: 14px; opacity: 0; transition: opacity .12s; }
.tile:is(:hover, :focus-within) .tile-menu { opacity: 1; }
.tile.previewed .tile-open { background: var(--wash); box-shadow: inset 0 0 0 2px color-mix(in srgb, var(--accent) 55%, transparent); }
@media (hover: none) { .tile-menu { opacity: 1; } }
.tool-filter { color: var(--muted); }
.tool-filter.filtered { color: rgb(var(--v-theme-primary)); }
.tool-count { padding-left: 12px; font-size: .78rem; opacity: .65; font-variant-numeric: tabular-nums; }
nav button { padding: 11px 1px; border-bottom: 3px solid transparent; font-size: .89rem; font-weight: 550; white-space: nowrap; color: var(--muted); }
nav button[aria-pressed=true] { border-color: var(--accent); color: var(--ink); }
nav span { font-size: .76rem; margin-left: 4px; }
.scroll { min-height: 0; flex: 1; overflow: auto; scrollbar-width: thin; padding: 16px clamp(16px, 3cqw, 40px) 42px; }
.content { display: flex; flex: 1; min-height: 0; }
.content > .scroll { min-width: 0; }
/* Listeneinträge werden auf breiten Flächen nicht endlos gestreckt. */
.row, .filter-empty, .truncated { max-width: 980px; }
.row.previewed { background: var(--wash); box-shadow: inset 3px 0 0 var(--accent); }
/* Lese-Spalte: Vorschau fest neben der Liste; ohne Auswahl die Eckdaten des Dossiers. */
.reader {
  padding: 0; /* den Innenabstand der Überblick-Randspalte (aside) nicht übernehmen */
  position: relative; flex: none; width: clamp(440px, 44%, 860px); min-height: 0; overflow-y: auto; scrollbar-width: thin;
  border-left: 1px solid var(--line); background: rgba(var(--v-theme-on-surface), .018);
}
.reader--note-editor { overflow: clip; }
.reader :deep(.doc-overlay) { background: rgb(var(--v-theme-surface)); -webkit-backdrop-filter: none; backdrop-filter: none; }
.note-suggestions-panel {
  --line: rgba(var(--v-theme-on-surface), .10);
  --muted: rgba(var(--v-theme-on-surface), .68);
  --ink: color-mix(in srgb, var(--accent) 78%, rgb(var(--v-theme-on-surface)));
  --wash: color-mix(in srgb, var(--accent) 10%, transparent);
}
.facts { display: grid; gap: 18px; padding: 24px clamp(20px, 3cqw, 36px) 32px; }
.facts--suggestions { min-height: 100%; padding-block: 24px; }
.facts-title { font-size: 1.05rem; font-weight: 650; letter-spacing: -.015em; }
.facts-metrics { margin: 0; min-width: 0; }
.facts dt { display: flex; align-items: center; gap: 7px; color: var(--muted); font-size: .79rem; }
.facts dt .v-icon { color: var(--ink); }
.facts dd { margin: 0; font-size: .88rem; font-weight: 560; overflow-wrap: anywhere; }
.facts-metrics {
  display: grid; grid-template-columns: repeat(auto-fit, minmax(min(150px, 100%), 1fr)); gap: 10px;
}
.facts-metrics > div {
  padding: 14px; border: 1px solid var(--line); border-radius: 14px;
  background: linear-gradient(145deg, var(--wash), transparent 90%);
}
.facts-metrics dd {
  margin-top: 8px; font-size: 1rem; font-weight: 650; font-variant-numeric: tabular-nums;
}
.facts-metrics > div:first-child dd { font-size: 1.35rem; line-height: 1.2; }
.facts-metrics small { display: block; margin-top: 4px; font-size: .75rem; font-weight: 450; }
.facts-people {
  min-width: 0; padding: 14px; border: 1px solid var(--line); border-radius: 14px;
}
.facts-people__head {
  display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px;
}
.facts-people__head h3 { display: flex; align-items: center; gap: 7px; font-size: .85rem; font-weight: 620; }
.facts-people__head h3 span {
  padding: 1px 6px; border-radius: 6px; color: var(--ink); background: var(--wash);
  font-size: .72rem; font-variant-numeric: tabular-nums;
}
.facts-people__link {
  display: inline-flex; align-items: center; gap: 2px; margin: -4px; padding: 4px;
  border-radius: 6px; color: var(--ink); font-size: .77rem;
}
.facts-people__link:is(:hover, :focus-visible) { background: var(--wash); }
.facts-people ul { list-style: none; margin: 10px 0 0; padding: 0; }
.facts-people li { display: flex; align-items: center; gap: 9px; padding: 7px 0; }
.facts-people li + li { border-top: 1px solid var(--line); }
.facts-people .avatar { width: 28px; height: 28px; border-radius: 9px; font-size: .68rem; }
.facts-people__name { min-width: 0; overflow-wrap: anywhere; }
.facts-people__name strong { font-size: .84rem; font-weight: 570; }
.facts-people__name small { display: block; font-size: .74rem; }
.facts-people__empty { margin-top: 8px; color: var(--muted); font-size: .8rem; }
.facts-updated {
  display: flex; flex-wrap: wrap; align-items: center; gap: 6px 12px; justify-content: space-between;
  padding: 12px 2px 0; border-top: 1px solid var(--line); color: var(--muted); font-size: .76rem;
}
.facts-updated > span { display: flex; align-items: center; gap: 6px; }
.facts-updated time { font-variant-numeric: tabular-nums; }
.facts-automation {
  display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap;
  gap: 12px; padding: 14px; border: 1px solid var(--line); border-radius: 14px;
}
.facts-automation h3 { font-size: .85rem; font-weight: 620; }
.facts-automation p {
  display: flex; align-items: center; gap: 7px; margin-top: 4px; color: var(--muted); font-size: .78rem;
}
.facts-automation p::before { content: ''; width: 7px; height: 7px; border-radius: 50%; background: currentColor; }
.facts-automation .is-enabled { color: var(--ink); }
.overview { display: grid; grid-template-columns: minmax(0, 2fr) minmax(235px, 1fr); gap: 32px; }
aside { border-left: 1px solid var(--line); padding-left: 24px; min-width: 0; }
.body p { white-space: pre-wrap; overflow-wrap: anywhere; line-height: 1.65; }
.bar { margin-bottom: 14px; flex-wrap: wrap; gap: 6px; }
.bar:not(:first-child) { margin-top: 24px; }
h2 { font-size: 1rem; font-weight: 620; overflow-wrap: anywhere; min-width: 0; flex: 1; }
.line, .row { width: 100%; padding: 14px 6px; border-bottom: 1px solid rgba(var(--v-theme-on-surface), .10); text-align: left; }
.doc-row { padding-inline-start: 13px; }
.case-notes-list { max-width: 980px; --notes-row-action-space: 28px; }
.case-notes-list .notes-ws__item-action:hover {
  background: color-mix(in srgb, var(--pm-accent, #006b75) 12%, transparent);
  color: var(--pm-accent, #006b75);
}
.line:hover, .row:has(button.body:hover) { background: rgba(var(--v-theme-on-surface), .045); }
/* Trennlinien nur zwischen Einträgen, nicht unter dem letzten. */
article.row:not(.point):last-of-type, .overview-notes > .line:last-child { border-bottom: 0; }
.body, .line b { flex: 1; min-width: 0; text-align: left; }
b { display: block; font-size: .91rem; font-weight: 580; overflow-wrap: anywhere; }
.body p { margin-top: 6px; font-size: .87rem; }
.line small { max-width: 48%; overflow-wrap: anywhere; }
/* Fakten-Reiter: Briefing; die Einzelbelege öffnen als Seitenleiste daneben. */
.facts-tab { display: grid; grid-template-columns: minmax(0, 1fr); gap: 32px; align-items: start; }
.facts-tab.with-sheet { grid-template-columns: minmax(0, 1fr) minmax(360px, 460px); }
.facts-sheet {
  position: sticky; top: 12px; display: grid; gap: 12px; max-height: calc(100vh - 140px); overflow: auto;
  padding: 14px 16px 18px; border-radius: 16px; border: 1px solid var(--line, rgba(var(--v-theme-on-surface), .08));
  background: rgb(var(--v-theme-surface));
}
.facts-sheet > header { display: flex; align-items: center; justify-content: space-between; }
.facts-sheet > header h2 { font-size: .95rem; font-weight: 650; }
.facts-sheet :deep(.cf-facts__list) { grid-template-columns: minmax(0, 1fr); }
@media (max-width: 1100px) {
  .facts-tab.with-sheet { grid-template-columns: minmax(0, 1fr); }
  .facts-sheet { position: static; max-height: none; }
}
/* Chronologie: eine Linie von oben bis unten, Jahre und Einträge sitzen als Knoten darauf. */
.track { position: relative; max-width: 980px; padding: 2px 0 28px 44px; }
.track-line {
  position: absolute; top: 14px; left: 15px; width: 2px; height: calc(100% - 14px); border-radius: 1px;
  background: color-mix(in srgb, var(--accent) 32%, rgb(var(--v-theme-surface)));
  -webkit-mask-image: linear-gradient(to top, transparent, #000 36px); mask-image: linear-gradient(to top, transparent, #000 36px);
}
.track > [data-grow="waiting"] { opacity: 0; }
.track > .year { position: relative; margin: 34px 0 10px; font-size: 1.2rem; font-weight: 650; line-height: 1.3; font-variant-numeric: tabular-nums; }
.track > .year:first-of-type { margin-top: 0; }
.year-node {
  position: absolute; top: calc(50% - 6px); left: -34px; width: 12px; height: 12px; border-radius: 50%;
  background: var(--accent); box-shadow: 0 0 0 4px rgb(var(--v-theme-surface));
}
.point { position: relative; border: 0; border-radius: 14px; padding: 12px 14px; }
.point + .point, .track :deep(.case-entry) + .point { margin-top: 8px; }
.track :deep(.case-entry) { width: min(420px, 100%); margin-inline-start: auto; }
.marker { position: absolute; top: 14px; left: -42px; width: 28px; height: 28px; border-radius: 50%; background: color-mix(in srgb, var(--accent) 13%, rgb(var(--v-theme-surface))); }
.truncated { margin: 12px 4px; font-size: .8rem; color: var(--muted); }
.form { display: grid; gap: 14px; padding-top: 6px; }
.chosen-contact { display: flex; align-items: center; gap: 12px; padding: 12px; border-radius: 12px; background: rgba(var(--v-theme-primary), .055); overflow-wrap: anywhere; }
.chosen-contact .avatar { flex: none; background: rgba(var(--v-theme-primary), .1); color: rgb(var(--v-theme-primary)); }
.choices { max-height: 42vh; overflow-y: auto; scrollbar-width: thin; }
.choices button[aria-pressed=true] { background: rgba(var(--v-theme-primary), .10); color: rgb(var(--v-theme-primary)); }
.issue, [role=alert] { padding: 10px 16px; font-size: .85rem; color: rgb(var(--v-theme-error)); }
@container (max-width: 780px) {
  .overview { grid-template-columns: minmax(0, 1fr); gap: 22px; }
  aside { padding: 0; border: 0; }
  nav { gap: 16px; }
}
@container (max-width: 510px) {

  .symbol { width: 44px; height: 44px; }
  .row, .line { gap: 4px; }

  .bar h2 { flex-basis: 100%; }
}
/* Schmaler: Aktionen nur als Symbole, damit alle Tabs sichtbar bleiben; der Name steht in Tooltip und aria-label. */
@container (max-width: 820px) {
  .tool-label, .tool-filter :deep(.v-btn__append) { display: none; }
  .tab-actions .v-btn:not(.v-btn--icon) { min-width: 0; padding: 0 8px; }
  .tab-actions :deep(.v-btn__prepend) { margin-inline: 0; }
}
.hero {
  position: relative; isolation: isolate; overflow: hidden; flex: none;
  margin: 12px clamp(12px, 2cqw, 28px) 4px; padding: 24px;
  border-radius: 20px; background: var(--wash);
}
.watermark { position: absolute; z-index: -1; right: 5%; font-size: 190px; color: var(--accent); opacity: .13; transform: rotate(-12deg); }
/* Aktionen aufs ganze Dossier (Favorit, Bearbeiten) rechts im Banner. */
.hero-title { display: flex; align-items: center; min-width: 0; }
.hero-title h1 { min-width: 0; }
.hero-actions { display: flex; flex: none; align-items: center; align-self: center; gap: 8px; margin-left: auto; }
.hero-action {
  background: rgb(var(--v-theme-surface)) !important; color: rgb(var(--v-theme-on-surface)) !important;
  box-shadow: 0 0 0 1px rgba(var(--v-theme-on-surface), .10);
}
.hero-action:hover { box-shadow: 0 0 0 1px color-mix(in srgb, var(--accent) 55%, transparent); }
.hero-action { min-width: 0; padding: 0 8px; }
.hero-star :deep(.v-icon) { color: var(--muted); }
.hero-star.favorite :deep(.v-icon) { color: #d49a1f; }
.hero h1 { font-size: clamp(1.38rem, 3cqw, 2rem); letter-spacing: -.025em; }
.hero .symbol { background: rgb(var(--v-theme-surface)); box-shadow: 0 4px 16px #13263710; }
.origin-mark { margin-right: 5px; vertical-align: -1px; color: color-mix(in srgb, var(--accent) 70%, rgb(var(--v-theme-on-surface))); opacity: .8; }
.filter-empty { padding: 26px 4px; color: var(--muted); font-size: .9rem; }
.main { min-width: 0; }
.avatar { display: grid; place-items: center; flex: none; width: 32px; height: 32px; border-radius: 50%; background: var(--wash); color: var(--ink); font-weight: 650; }
.track h3 { font-size: .83rem; color: var(--muted); font-weight: 600; margin: 20px 0 6px 14px; }
.track .year + h3 { margin-top: 0; }
.point.event { background: linear-gradient(100deg, var(--wash), transparent); }
.event .marker { background: rgb(var(--v-theme-surface)); border: 2px solid var(--accent); }
.entry .paper { float: left; margin-right: 14px; }
@media (prefers-reduced-motion: no-preference) {
  .detail:not(.pm-no-animations *) .scroll { animation: reveal-detail 190ms ease-out; }
}
@keyframes reveal-detail { from { opacity: 0; transform: translateY(5px); } }
@container (max-width: 510px) {
  .hero { padding: 14px; gap: 12px; }
  .watermark { display: none; }
  .point { padding: 8px; }
  .entry .paper { float: none; margin-bottom: 6px; }
}

.detail :deep(.v-btn) { text-transform: none; letter-spacing: normal; border-radius: 10px; }
nav span { display: inline-block; padding: 1px 6px; border-radius: 6px; background: rgba(var(--v-theme-on-surface),.055); }
nav button[aria-pressed=true] span { background: var(--wash); }
.avatar { font-size: .79rem; border-radius: 12px; width: 40px; height: 40px; }
aside .line { gap: 12px; padding: 10px 6px; border: 0; border-radius: 12px; }
aside .bar { margin-bottom: 6px; }
.tools { margin-top: 18px; border-top: 1px solid var(--line); padding-top: 14px; }
.tools > button { display: flex; align-items: center; gap: 10px; width: 100%; padding: 10px; color: var(--ink); font-size: .86rem; font-weight: 550; border-radius: 10px; }
.tools > button:hover { background: var(--wash); }
@container (max-width: 780px) {
  .overview .bar h2 { flex-basis: auto; }
}

.welcome { text-align: center; padding-top: clamp(8px,3cqw,42px); }
.welcome h2 { font-size: clamp(1.15rem,2cqw,1.52rem); letter-spacing: -.025em; margin-bottom: 22px; }
.starters { display: grid; grid-template-columns: repeat(var(--columns),minmax(0,1fr)); gap: clamp(10px,1.5cqw,22px); max-width: calc(280px * var(--columns)); margin: auto; }
.starters button {
  display: flex; flex-direction: column; align-items: center; padding: 24px 12px; gap: 5px;
  background: linear-gradient(155deg,var(--wash),transparent 80%); border: 1px solid var(--line);
  border-radius: 18px; overflow-wrap: anywhere;
}
.art { position: relative; display: grid; place-items: center; width: 60px; height: 60px; margin: 4px 0 14px; color: var(--ink); isolation: isolate; }
.art::before, .art::after { content: ''; position: absolute; inset: 0; border-radius: 17px; z-index: -1; background: rgb(var(--v-theme-surface)); box-shadow: 0 4px 15px #13263710; }
.art::before { transform: translate(-5px,2px) rotate(-13deg); background: var(--accent); opacity: .24; }
.starters button:nth-child(even) .art::before { transform: translate(5px,2px) rotate(13deg); }
.starters strong { font-size: .96rem; font-weight: 620; }
.starters button:is(:hover,:focus-visible) { border-color: var(--accent); }
.welcome-entry { max-width: 430px; margin: 8px auto 0; }
.welcome-text { max-width: 520px; margin: -10px auto 22px; color: var(--muted); font-size: .88rem; line-height: 1.6; }
.starters button { position: relative; }
.welcome-progress { margin-bottom: 22px; }
.starter-busy { position: absolute; top: 12px; right: 12px; color: var(--accent); }
@media (prefers-reduced-motion: no-preference) {
  .art { transition: transform 180ms ease-out; }
  .starters button:is(:hover,:focus-visible) .art { transform: translateY(-4px); }
}
@container (max-width: 790px) {
  .starters { grid-template-columns: repeat(min(2,var(--columns)),minmax(0,1fr)); }
  .starters button { padding: 16px 8px; }
}
@container (max-width: 410px) {
  .starters small { display: none; }
  .art { width: 46px; height: 46px; margin-bottom: 8px; }
  .starters strong { font-size: .83rem; }
}
</style>
