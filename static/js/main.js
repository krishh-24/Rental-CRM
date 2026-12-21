/**
 * Rental CRM - Main JavaScript
 * Handles common UI interactions, currency formatting, and utilities
 */

// ========================================
// Global Configuration
// ========================================
const CRM_CONFIG = {
    currency: 'INR',
    currencySymbol: '₹',
    locale: 'en-IN',
    dateFormat: 'dd/MM/yyyy',
    dateTimeFormat: 'dd/MM/yyyy HH:mm',
};

// ========================================
// Currency Formatting (INR)
// ========================================
function formatCurrency(amount, options = {}) {
    const {
        symbol = CRM_CONFIG.currencySymbol,
        locale = CRM_CONFIG.locale,
        minimumFractionDigits = 2,
        maximumFractionDigits = 2,
        showSign = false,
    } = options;

    if (amount === null || amount === undefined || isNaN(amount)) {
        return `${symbol}0.00`;
    }

    const formatter = new Intl.NumberFormat(locale, {
        style: 'currency',
        currency: CRM_CONFIG.currency,
        minimumFractionDigits,
        maximumFractionDigits,
    });

    let formatted = formatter.format(Math.abs(amount));

    // Add sign for positive/negative
    if (showSign) {
        formatted = (amount >= 0 ? '+' : '-') + formatted;
    } else if (amount < 0) {
        formatted = '-' + formatted;
    }

    return formatted;
}

function parseCurrency(value) {
    if (typeof value === 'number') return value;
    if (!value) return 0;

    // Remove currency symbol, commas, and spaces
    const cleaned = String(value).replace(/[₹,\s]/g, '');
    const parsed = parseFloat(cleaned);
    return isNaN(parsed) ? 0 : parsed;
}

// ========================================
// Date Formatting
// ========================================
function formatDate(date, options = {}) {
    if (!date) return '';

    const d = date instanceof Date ? date : new Date(date);
    if (isNaN(d.getTime())) return '';

    const defaultOptions = {
        day: '2-digit',
        month: '2-digit',
        year: 'numeric',
        ...options,
    };

    return new Intl.DateTimeFormat('en-GB', defaultOptions).format(d);
}

function formatDateTime(date, options = {}) {
    return formatDate(date, {
        hour: '2-digit',
        minute: '2-digit',
        hour12: false,
        ...options,
    });
}

function formatRelativeTime(date) {
    if (!date) return '';

    const d = date instanceof Date ? date : new Date(date);
    if (isNaN(d.getTime())) return '';

    const now = new Date();
    const diffMs = now - d;
    const diffSecs = Math.floor(diffMs / 1000);
    const diffMins = Math.floor(diffSecs / 60);
    const diffHours = Math.floor(diffMins / 60);
    const diffDays = Math.floor(diffHours / 24);

    if (diffSecs < 60) return 'Just now';
    if (diffMins < 60) return `${diffMins}m ago`;
    if (diffHours < 24) return `${diffHours}h ago`;
    if (diffDays < 7) return `${diffDays}d ago`;

    return formatDate(d);
}

// ========================================
// DOM Utilities
// ========================================
function $(selector, context = document) {
    return context.querySelector(selector);
}

function $$(selector, context = document) {
    return Array.from(context.querySelectorAll(selector));
}

function createElement(html) {
    const template = document.createElement('template');
    template.innerHTML = html.trim();
    return template.content.firstChild;
}

function addClass(element, ...classes) {
    element.classList.add(...classes);
    return element;
}

function removeClass(element, ...classes) {
    element.classList.remove(...classes);
    return element;
}

function toggleClass(element, className, force) {
    element.classList.toggle(className, force);
    return element;
}

// ========================================
// Loading States
// ========================================
function showLoading(element, overlay = true) {
    if (overlay) {
        const loader = createElement(`
            <div class="loading-overlay">
                <div class="spinner-border text-primary" role="status">
                    <span class="visually-hidden">Loading...</span>
                </div>
            </div>
        `);
        element.style.position = 'relative';
        element.appendChild(loader);
    } else {
        element.disabled = true;
        element.dataset.originalText = element.innerHTML;
        element.innerHTML = `
            <span class="spinner-border spinner-border-sm me-2" role="status" aria-hidden="true"></span>
            Loading...
        `;
    }
}

function hideLoading(element, overlay = true) {
    if (overlay) {
        const loader = element.querySelector('.loading-overlay');
        if (loader) loader.remove();
    } else {
        element.disabled = false;
        if (element.dataset.originalText) {
            element.innerHTML = element.dataset.originalText;
            delete element.dataset.originalText;
        }
    }
}

// ========================================
// Toast Notifications
// ========================================
function showToast(message, type = 'info', duration = 5000) {
    const container = getOrCreateToastContainer();

    const toastEl = createElement(`
        <div class="toast align-items-center text-white bg-${type} border-0" role="alert" aria-live="assertive" aria-atomic="true">
            <div class="d-flex">
                <div class="toast-body">${message}</div>
                <button type="button" class="btn-close btn-close-white me-2 m-auto" data-bs-dismiss="toast" aria-label="Close"></button>
            </div>
        </div>
    `);

    container.appendChild(toastEl);
    const toast = new bootstrap.Toast(toastEl, { delay: duration });
    toast.show();

    toastEl.addEventListener('hidden.bs.toast', () => toastEl.remove());
}

function getOrCreateToastContainer() {
    let container = $('#toast-container');
    if (!container) {
        container = createElement(`
            <div id="toast-container" class="toast-container position-fixed bottom-0 end-0 p-3" style="z-index: 1080;"></div>
        `);
        document.body.appendChild(container);
    }
    return container;
}

// ========================================
// Confirm Dialog
// ========================================
function confirmAction(message, callback, options = {}) {
    const {
        title = 'Confirm Action',
        confirmText = 'Confirm',
        cancelText = 'Cancel',
        confirmClass = 'btn-danger',
    } = options;

    const modalEl = createElement(`
        <div class="modal fade" tabindex="-1" aria-hidden="true">
            <div class="modal-dialog modal-dialog-centered">
                <div class="modal-content">
                    <div class="modal-header">
                        <h5 class="modal-title">${title}</h5>
                        <button type="button" class="btn-close" data-bs-dismiss="modal" aria-label="Close"></button>
                    </div>
                    <div class="modal-body">${message}</div>
                    <div class="modal-footer">
                        <button type="button" class="btn btn-secondary" data-bs-dismiss="modal">${cancelText}</button>
                        <button type="button" class="btn ${confirmClass}" data-confirm="true">${confirmText}</button>
                    </div>
                </div>
            </div>
        </div>
    `);

    document.body.appendChild(modalEl);
    const modal = new bootstrap.Modal(modalEl);
    modal.show();

    modalEl.querySelector('[data-confirm="true"]').addEventListener('click', () => {
        modal.hide();
        callback(true);
    });

    modalEl.addEventListener('hidden.bs.modal', () => {
        modalEl.remove();
    });
}

// ========================================
// Form Utilities
// ========================================
function serializeForm(form) {
    const formData = new FormData(form);
    const data = {};
    for (const [key, value] of formData.entries()) {
        if (data[key]) {
            // Handle multiple values (checkboxes, multi-select)
            if (!Array.isArray(data[key])) {
                data[key] = [data[key]];
            }
            data[key].push(value);
        } else {
            data[key] = value;
        }
    }
    return data;
}

function populateForm(form, data) {
    for (const [key, value] of Object.entries(data)) {
        const field = form.querySelector(`[name="${key}"]`);
        if (!field) continue;

        if (field.type === 'checkbox') {
            field.checked = Array.isArray(value) ? value.includes(field.value) : Boolean(value);
        } else if (field.type === 'radio') {
            field.checked = field.value === String(value);
        } else if (field.tagName === 'SELECT' && field.multiple) {
            Array.from(field.options).forEach(opt => {
                opt.selected = Array.isArray(value) ? value.includes(opt.value) : false;
            });
        } else {
            field.value = value ?? '';
        }
    }
}

function clearForm(form) {
    form.reset();
    // Clear any validation states
    $$('.is-invalid, .is-valid', form).forEach(el => {
        removeClass(el, 'is-invalid', 'is-valid');
    });
    $$('.invalid-feedback', form).forEach(el => el.remove());
}

function validateForm(form) {
    let isValid = true;
    const requiredFields = form.querySelectorAll('[required]');

    requiredFields.forEach(field => {
        if (!field.value.trim()) {
            addClass(field, 'is-invalid');
            isValid = false;

            // Add feedback if not present
            if (!field.nextElementSibling?.classList.contains('invalid-feedback')) {
                const feedback = createElement(`<div class="invalid-feedback">This field is required.</div>`);
                field.parentNode.insertBefore(feedback, field.nextSibling);
            }
        } else {
            removeClass(field, 'is-invalid');
            addClass(field, 'is-valid');
        }
    });

    return isValid;
}

// ========================================
// Table Utilities
// ========================================
function formatTableCurrency(cells, options = {}) {
    cells.forEach(cell => {
        const value = parseCurrency(cell.textContent);
        cell.textContent = formatCurrency(value, options);
        if (value > 0) addClass(cell, 'currency-positive');
        else if (value < 0) addClass(cell, 'currency-negative');
    });
}

function sortTable(table, columnIndex, direction = 'asc') {
    const tbody = table.querySelector('tbody');
    const rows = Array.from(tbody.querySelectorAll('tr'));

    rows.sort((a, b) => {
        const aVal = a.cells[columnIndex].textContent.trim();
        const bVal = b.cells[columnIndex].textContent.trim();

        // Try numeric comparison first
        const aNum = parseCurrency(aVal);
        const bNum = parseCurrency(bVal);

        let comparison = 0;
        if (!isNaN(aNum) && !isNaN(bNum)) {
            comparison = aNum - bNum;
        } else {
            comparison = aVal.localeCompare(bVal, undefined, { numeric: true });
        }

        return direction === 'asc' ? comparison : -comparison;
    });

    rows.forEach(row => tbody.appendChild(row));
}

// ========================================
// Chart.js Helpers
// ========================================
const CHART_COLORS = {
    primary: '#2563eb',
    success: '#16a34a',
    warning: '#f59e0b',
    danger: '#dc2626',
    info: '#0891b2',
    gray: '#64748b',
};

const CHART_DEFAULTS = {
    responsive: true,
    maintainAspectRatio: false,
    plugins: {
        legend: {
            display: true,
            position: 'top',
            labels: {
                usePointStyle: true,
                padding: 16,
                font: { size: 12 },
            },
        },
        tooltip: {
            backgroundColor: 'rgba(15, 23, 42, 0.9)',
            titleFont: { size: 13, weight: '600' },
            bodyFont: { size: 12 },
            padding: 12,
            cornerRadius: 8,
            displayColors: true,
            callbacks: {
                label: (context) => {
                    const label = context.dataset.label || '';
                    const value = context.parsed.y ?? context.parsed;
                    return `${label}: ${formatCurrency(value)}`;
                },
            },
        },
    },
    scales: {
        y: {
            beginAtZero: true,
            grid: { color: 'rgba(0, 0, 0, 0.05)' },
            ticks: {
                callback: (value) => formatCurrency(value, { minimumFractionDigits: 0, maximumFractionDigits: 0 }),
            },
        },
        x: {
            grid: { display: false },
        },
    },
};

function createChart(ctx, type, data, options = {}) {
    const config = {
        type,
        data,
        options: { ...CHART_DEFAULTS, ...options },
    };
    return new Chart(ctx, config);
}

function createLineChart(ctx, labels, datasets, options = {}) {
    return createChart(ctx, 'line', { labels, datasets }, {
        elements: {
            line: { tension: 0.3, borderWidth: 2 },
            point: { radius: 4, hoverRadius: 6 },
        },
        ...options,
    });
}

function createBarChart(ctx, labels, datasets, options = {}) {
    return createChart(ctx, 'bar', { labels, datasets }, {
        ...options,
    });
}

function createDoughnutChart(ctx, labels, datasets, options = {}) {
    return createChart(ctx, 'doughnut', { labels, datasets }, {
        cutout: '65%',
        plugins: {
            ...CHART_DEFAULTS.plugins,
            legend: { position: 'right' },
        },
        ...options,
    });
}

// ========================================
// AJAX Helpers
// ========================================
async function apiRequest(url, options = {}) {
    const defaultOptions = {
        headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': getCSRFToken(),
            'X-Requested-With': 'XMLHttpRequest',
        },
        credentials: 'same-origin',
    };

    const mergedOptions = {
        ...defaultOptions,
        ...options,
        headers: { ...defaultOptions.headers, ...options.headers },
    };

    try {
        const response = await fetch(url, mergedOptions);

        if (!response.ok) {
            const error = await response.json().catch(() => ({}));
            throw new Error(error.detail || `HTTP ${response.status}`);
        }

        const contentType = response.headers.get('content-type');
        if (contentType?.includes('application/json')) {
            return await response.json();
        }
        return await response.text();
    } catch (error) {
        console.error('API Request failed:', error);
        throw error;
    }
}

function getCSRFToken() {
    const cookie = document.cookie.split('; ').find(row => row.startsWith('csrftoken='));
    return cookie ? cookie.split('=')[1] : '';
}

// ========================================
// Initialize on DOM Ready
// ========================================
document.addEventListener('DOMContentLoaded', () => {
    // Auto-format currency elements
    $$('[data-currency]').forEach(el => {
        const value = parseCurrency(el.textContent || el.value);
        const showSign = el.dataset.currencySign === 'true';
        el.textContent = formatCurrency(value, { showSign });
    });

    // Auto-format date elements
    $$('[data-date]').forEach(el => {
        const value = el.textContent || el.value;
        if (value) el.textContent = formatDate(value);
    });

    // Auto-format datetime elements
    $$('[data-datetime]').forEach(el => {
        const value = el.textContent || el.value;
        if (value) el.textContent = formatDateTime(value);
    });

    // Add hover effect to cards
    $$('.stat-card, .card').forEach(card => {
        card.addEventListener('mouseenter', () => addClass(card, 'shadow-lg'));
        card.addEventListener('mouseleave', () => removeClass(card, 'shadow-lg'));
    });

    // Initialize tooltips
    $$('[data-bs-toggle="tooltip"]').forEach(el => new bootstrap.Tooltip(el));

    // Initialize popovers
    $$('[data-bs-toggle="popover"]').forEach(el => new bootstrap.Popover(el));

    // Form validation enhancement
    $$('form[novalidate]').forEach(form => {
        form.addEventListener('submit', (e) => {
            if (!form.checkValidity()) {
                e.preventDefault();
                e.stopPropagation();
            }
            form.classList.add('was-validated');
        });
    });
});

// ========================================
// Export for module usage (if needed)
// ========================================
window.CRM = {
    formatCurrency,
    parseCurrency,
    formatDate,
    formatDateTime,
    formatRelativeTime,
    showToast,
    confirmAction,
    apiRequest,
    createChart,
    createLineChart,
    createBarChart,
    createDoughnutChart,
    CHART_COLORS,
};