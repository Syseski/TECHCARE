document.addEventListener('DOMContentLoaded', () => {
  // 1. Sticky Header Scroll Shadow & Mobile Nav Toggle
  const header = document.querySelector('.top');
  const navToggle = document.querySelector('[data-nav-toggle]');
  const navMenu = document.querySelector('[data-nav-menu]');

  if (header) {
    const onScroll = () => header.classList.toggle('scrolled', window.scrollY > 8);
    window.addEventListener('scroll', onScroll, { passive: true });
    onScroll();
  }

  if (navToggle && navMenu) {
    navToggle.addEventListener('click', () => {
      const open = navMenu.classList.toggle('open');
      navToggle.setAttribute('aria-expanded', String(open));
      navToggle.textContent = open ? '✕' : '☰';
    });
  }

  // 2. Toast Utility & Flash Auto-dismiss
  let toastTimer = null;
  function showToast(message) {
    let toast = document.querySelector('.toast');
    if (!toast) {
      toast = document.createElement('div');
      toast.className = 'toast';
      document.body.appendChild(toast);
    }
    toast.textContent = message;
    toast.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toast.classList.remove('show'), 2600);
  }

  document.querySelectorAll('.flash-close').forEach((btn) => {
    btn.addEventListener('click', () => btn.closest('.flash')?.remove());
  });

  // 3. Interactive Hero Screen Status Ticker
  const statusChip = document.querySelector('[data-hero-ticker]');
  if (statusChip) {
    const statuses = [
      'SYSTEM CHECK · READY',
      'POWER RAIL · 14 RULES',
      'DISPLAY SIGNAL · 11 RULES',
      'THERMAL ENGINE · 12 RULES',
    ];
    let idx = 0;
    setInterval(() => {
      idx = (idx + 1) % statuses.length;
      statusChip.style.opacity = '0';
      setTimeout(() => {
        statusChip.textContent = statuses[idx];
        statusChip.style.opacity = '1';
      }, 220);
    }, 2600);
  }

  // 4. Quick Symptom Finder (Home & Topics Pages)
  const finderInput = document.querySelector('[data-symptom-input]');
  const finderClear = document.querySelector('[data-symptom-clear]');
  const finderStatus = document.querySelector('[data-symptom-status]');
  const symptomChips = document.querySelectorAll('[data-symptom-chip]');
  const topicCards = document.querySelectorAll('[data-topic-card]');

  function filterTopics(query) {
    const q = query.trim().toLowerCase();
    if (finderClear) {
      finderClear.classList.toggle('visible', q.length > 0);
    }

    if (!q) {
      topicCards.forEach((card) => {
        card.classList.remove('highlighted', 'dimmed');
      });
      if (finderStatus) finderStatus.textContent = '';
      return;
    }

    let matchedNames = [];
    topicCards.forEach((card) => {
      const haystack = (card.dataset.keywords || '').toLowerCase();
      const title = card.dataset.title || '';
      const words = q.split(/\s+/).filter(Boolean);
      const isMatch = words.some((w) => haystack.includes(w));
      card.classList.toggle('highlighted', isMatch);
      card.classList.toggle('dimmed', !isMatch);
      if (isMatch) matchedNames.push(title);
    });

    if (finderStatus) {
      if (matchedNames.length > 0) {
        finderStatus.textContent = `Recommended category: ${matchedNames.join(', ')} — click the highlighted card below.`;
      } else {
        finderStatus.textContent = 'No exact keyword match. Try choosing one of the 3 categories below.';
      }
    }
  }

  if (finderInput && topicCards.length) {
    finderInput.addEventListener('input', () => {
      symptomChips.forEach((c) => c.classList.remove('active'));
      filterTopics(finderInput.value);
    });

    finderClear?.addEventListener('click', () => {
      finderInput.value = '';
      symptomChips.forEach((c) => c.classList.remove('active'));
      filterTopics('');
      finderInput.focus();
    });

    symptomChips.forEach((chip) => {
      chip.addEventListener('click', () => {
        const wasActive = chip.classList.contains('active');
        symptomChips.forEach((c) => c.classList.remove('active'));
        if (wasActive) {
          finderInput.value = '';
          filterTopics('');
        } else {
          chip.classList.add('active');
          const term = chip.dataset.symptomChip || '';
          finderInput.value = term;
          filterTopics(term);
        }
      });
    });
  }

  // 5. Diagnostic Keyboard Shortcuts & Logic Operator Highlighting
  const diagForm = document.querySelector('[data-diagnostic-form]');
  const backForm = document.querySelector('[data-back-form]');

  if (diagForm) {
    const yesBtn = diagForm.querySelector('button[value="Yes"], button[value="yes"]');
    const noBtn = diagForm.querySelector('button[value="No"], button[value="no"]');

    document.addEventListener('keydown', (e) => {
      if (['INPUT', 'TEXTAREA'].includes(document.activeElement?.tagName)) return;
      const key = e.key.toLowerCase();
      if (key === 'y' && yesBtn) {
        e.preventDefault();
        yesBtn.classList.add('selected');
        setTimeout(() => yesBtn.click(), 120);
      } else if (key === 'n' && noBtn) {
        e.preventDefault();
        noBtn.classList.add('selected');
        setTimeout(() => noBtn.click(), 120);
      } else if (e.key === 'Backspace' && backForm) {
        e.preventDefault();
        backForm.submit();
      }
    });
  }

  document.querySelectorAll('[data-format-logic]').forEach((el) => {
    const safe = el.textContent
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;');
    el.innerHTML = safe.replace(
      /\b(AND|OR)\b/g,
      '<span class="logic-op">$1</span>'
    );
  });

  // 6. Result Action Checklist, Copy Summary & Print
  const actionCheckboxes = document.querySelectorAll('[data-action-check]');
  const checklistLabel = document.querySelector('[data-checklist-label]');
  const checklistBar = document.querySelector('[data-checklist-bar]');

  function updateChecklist() {
    if (!actionCheckboxes.length) return;
    let done = 0;
    actionCheckboxes.forEach((cb) => {
      const card = cb.closest('.matched');
      if (cb.checked) done++;
      card?.classList.toggle('checked', cb.checked);
    });
    const pct = Math.round((done / actionCheckboxes.length) * 100);
    if (checklistLabel) {
      checklistLabel.textContent = `${done} of ${actionCheckboxes.length} actions checked`;
    }
    if (checklistBar) {
      checklistBar.style.width = `${pct}%`;
    }
  }

  if (actionCheckboxes.length) {
    actionCheckboxes.forEach((cb) => cb.addEventListener('change', updateChecklist));
    updateChecklist();
  }

  const copyBtn = document.querySelector('[data-copy-summary]');
  if (copyBtn) {
    copyBtn.addEventListener('click', async () => {
      const text = copyBtn.dataset.copySummary || '';
      try {
        await navigator.clipboard.writeText(text);
        showToast('Diagnostic summary copied to clipboard!');
      } catch {
        showToast('Could not copy automatically. Use Print instead.');
      }
    });
  }

  const printBtn = document.querySelector('[data-print-report]');
  if (printBtn) {
    printBtn.addEventListener('click', () => window.print());
  }

  // 7. History Page Category Filter
  const historyTabs = document.querySelectorAll('[data-history-filter]');
  const historyRows = document.querySelectorAll('[data-history-row]');

  if (historyTabs.length && historyRows.length) {
    historyTabs.forEach((tab) => {
      tab.addEventListener('click', () => {
        historyTabs.forEach((t) => t.classList.remove('active'));
        tab.classList.add('active');
        const target = tab.dataset.historyFilter;
        historyRows.forEach((row) => {
          const match = target === 'all' || row.dataset.topic === target;
          row.style.display = match ? '' : 'none';
        });
      });
    });
  }

  // 8. Expert Login Helpers (Show/Hide Password + Quick Fill Demo)
  const pwdInput = document.querySelector('[data-password-input]');
  const pwdToggle = document.querySelector('[data-password-toggle]');
  const fillDemoBtn = document.querySelector('[data-fill-demo]');

  if (pwdInput && pwdToggle) {
    pwdToggle.addEventListener('click', () => {
      const isHidden = pwdInput.type === 'password';
      pwdInput.type = isHidden ? 'text' : 'password';
      pwdToggle.textContent = isHidden ? 'Hide' : 'Show';
    });
  }

  if (pwdInput && fillDemoBtn) {
    fillDemoBtn.addEventListener('click', () => {
      pwdInput.value = 'techcare123';
      pwdInput.focus();
      showToast('Demo password filled.');
    });
  }

  const fillUserDemoBtn = document.querySelector('[data-fill-user-demo]');
  const loginUserInput = document.querySelector('[data-login-username]');
  if (fillUserDemoBtn && loginUserInput && pwdInput) {
    fillUserDemoBtn.addEventListener('click', () => {
      loginUserInput.value = 'testuser';
      pwdInput.value = 'techcare123';
      loginUserInput.focus();
      showToast('Demo user credentials filled.');
    });
  }

  // Forward Chaining live symptom counter
  const symptomCheckboxes = document.querySelectorAll('[data-symptom-checkbox]');
  const symptomCountEl = document.querySelector('[data-symptom-selected-count]');
  const symptomResetBtn = document.querySelector('[data-symptom-reset]');
  if (symptomCheckboxes.length && symptomCountEl) {
    const updateSymptomCount = () => {
      const n = Array.from(symptomCheckboxes).filter((cb) => cb.checked).length;
      symptomCountEl.textContent = `${n} symptom(s) selected`;
    };
    symptomCheckboxes.forEach((cb) => cb.addEventListener('change', updateSymptomCount));
    symptomResetBtn?.addEventListener('click', () => setTimeout(updateSymptomCount, 10));
    updateSymptomCount();
  }

  // 9. Expert Dashboard Search & Category Tabs
  const ruleSearch = document.querySelector('[data-rule-search]');
  const ruleTabs = document.querySelectorAll('[data-rule-tab]');
  const ruleSections = document.querySelectorAll('[data-rule-section]');
  const ruleCountBadge = document.querySelector('[data-rule-count]');

  function filterExpertRules() {
    if (!ruleSections.length) return;
    const query = (ruleSearch?.value || '').trim().toLowerCase();
    const activeTab = document.querySelector('[data-rule-tab].active')?.dataset.ruleTab || 'all';
    let visibleCount = 0;

    ruleSections.forEach((section) => {
      const slug = section.dataset.ruleSection;
      const tabMatch = activeTab === 'all' || slug === activeTab;
      if (!tabMatch) {
        section.style.display = 'none';
        return;
      }

      let sectionVisible = 0;
      section.querySelectorAll('[data-rule-row]').forEach((row) => {
        const text = row.textContent.toLowerCase();
        const match = !query || text.includes(query);
        row.style.display = match ? '' : 'none';
        if (match) {
          sectionVisible++;
          visibleCount++;
        }
      });

      section.style.display = sectionVisible > 0 ? '' : 'none';
    });

    if (ruleCountBadge) {
      ruleCountBadge.textContent = `Showing ${visibleCount} rule(s)`;
    }
  }

  if (ruleSearch) {
    ruleSearch.addEventListener('input', filterExpertRules);
  }
  ruleTabs.forEach((tab) => {
    tab.addEventListener('click', () => {
      ruleTabs.forEach((t) => t.classList.remove('active'));
      tab.classList.add('active');
      filterExpertRules();
    });
  });

  // 10. Live Preview on Rule Edit Page
  const editQuestion = document.querySelector('[data-live-input="question"]');
  const editCause = document.querySelector('[data-live-input="cause"]');
  const editAction = document.querySelector('[data-live-input="action"]');

  function syncLivePreview() {
    const qOut = document.querySelector('[data-live-output="question"]');
    const cOut = document.querySelector('[data-live-output="cause"]');
    const aOut = document.querySelector('[data-live-output="action"]');
    if (qOut && editQuestion) qOut.textContent = editQuestion.value.trim() || 'Diagnostic question preview...';
    if (cOut && editCause) cOut.textContent = editCause.value.trim() || 'Recommended troubleshooting action';
    if (aOut && editAction) aOut.textContent = editAction.value.trim() || 'Recommended action preview...';
  }

  if (editQuestion || editCause || editAction) {
    [editQuestion, editCause, editAction].forEach((el) => {
      el?.addEventListener('input', syncLivePreview);
    });
    syncLivePreview();
  }

  // 11. Interactive Feedback Star Picker & Character Counter
  const starPicker = document.querySelector('[data-star-picker]');
  if (starPicker) {
    const starInput = starPicker.querySelector('[data-star-input]');
    const starBtns = starPicker.querySelectorAll('[data-star-value]');
    const starLabel = starPicker.querySelector('[data-star-label]');
    const labels = {
      1: '1 / 5 · Poor',
      2: '2 / 5 · Fair',
      3: '3 / 5 · Good',
      4: '4 / 5 · Very Good',
      5: '5 / 5 · Excellent',
    };

    let currentVal = Number(starInput?.value || 5);

    function paintStars(val) {
      starBtns.forEach((btn) => {
        const n = Number(btn.dataset.starValue);
        btn.classList.toggle('active', n <= val);
      });
      if (starLabel) starLabel.textContent = labels[val] || '';
    }

    starBtns.forEach((btn) => {
      const val = Number(btn.dataset.starValue);
      btn.addEventListener('mouseenter', () => paintStars(val));
      btn.addEventListener('click', () => {
        currentVal = val;
        if (starInput) starInput.value = String(val);
        paintStars(currentVal);
      });
    });

    starPicker.addEventListener('mouseleave', () => paintStars(currentVal));
    paintStars(currentVal);
  }

  const charInput = document.querySelector('[data-char-input]');
  const charCount = document.querySelector('[data-char-count]');
  if (charInput && charCount) {
    const maxLen = charInput.getAttribute('maxlength') || 500;
    const updateCount = () => {
      charCount.textContent = `${charInput.value.length} / ${maxLen}`;
    };
    charInput.addEventListener('input', updateCount);
    updateCount();
  }

  // 12. Session Feedback Form Modal & Thank-You Popup
  const fbFormModal = document.querySelector('[data-feedback-form-modal]');
  const fbForm = fbFormModal?.querySelector('[data-fb-form]');
  const fbSessionLabel = fbFormModal?.querySelector('[data-fb-session-label]');

  if (fbFormModal && fbForm) {
    const closeFormModal = () => {
      fbFormModal.hidden = true;
    };

    document.querySelectorAll('[data-open-feedback]').forEach((btn) => {
      btn.addEventListener('click', () => {
        fbForm.action = btn.dataset.action || '';
        if (fbSessionLabel) fbSessionLabel.textContent = btn.dataset.label || '';
        fbFormModal.hidden = false;
        fbForm.querySelector('textarea')?.focus();
      });
    });

    fbFormModal.querySelectorAll('[data-modal-close]').forEach((btn) => {
      btn.addEventListener('click', closeFormModal);
    });

    fbFormModal.addEventListener('click', (e) => {
      if (e.target === fbFormModal) closeFormModal();
    });

    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && !fbFormModal.hidden) {
        closeFormModal();
      }
    });
  }

  const feedbackModal = document.querySelector('[data-feedback-modal]');
  if (feedbackModal) {
    const closeModal = () => {
      feedbackModal.remove();
      if (window.location.search.includes('feedback_submitted=1')) {
        window.history.replaceState({}, '', window.location.pathname);
      }
    };

    feedbackModal.querySelectorAll('[data-modal-close]').forEach((btn) => {
      btn.addEventListener('click', closeModal);
    });

    feedbackModal.addEventListener('click', (e) => {
      if (e.target === feedbackModal) closeModal();
    });

    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && document.body.contains(feedbackModal)) {
        closeModal();
      }
    });
  }

  // 13. Feedback Showcase Category Filter
  const fbFilterTabs = document.querySelectorAll('[data-feedback-filter]');
  const fbCards = document.querySelectorAll('[data-feedback-card]');
  if (fbFilterTabs.length && fbCards.length) {
    fbFilterTabs.forEach((tab) => {
      tab.addEventListener('click', () => {
        fbFilterTabs.forEach((t) => t.classList.remove('active'));
        tab.classList.add('active');
        const target = tab.dataset.feedbackFilter;
        fbCards.forEach((card) => {
          const match = target === 'all' || card.dataset.topic === target;
          card.style.display = match ? '' : 'none';
        });
      });
    });
  }
});
