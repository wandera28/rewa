const monthSelect = document.getElementById('monthSelect');
let activeView = 'payroll';
let payrollEmployees = [];

const months = [];
const now = new Date();
for (let index = -2; index < 12; index += 1) {
  const date = new Date(now.getFullYear(), now.getMonth() + index, 1);
  months.push(date.toLocaleString('en-US', { month: 'long', year: 'numeric' }));
}
monthSelect.innerHTML = months.map((month) => `<option>${month}</option>`).join('');
monthSelect.value = now.toLocaleString('en-US', { month: 'long', year: 'numeric' });

function ugx(value) {
  return 'UGX ' + Number(value || 0).toLocaleString('en-US');
}

function escapeHtml(value) {
  const node = document.createElement('span');
  node.textContent = value;
  return node.innerHTML;
}

function refreshIcons() {
  if (window.lucide) window.lucide.createIcons();
}

function showToast(message) {
  const toast = document.getElementById('toast');
  toast.textContent = message;
  toast.classList.add('show');
  setTimeout(() => toast.classList.remove('show'), 1800);
}

async function api(url, options = {}) {
  const response = await fetch(url, options);
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new Error(data.error || 'The request failed');
  }
  return response.status === 204 ? null : response.json();
}

function updateTotals() {
  let days = 0;
  let gross = 0;
  let active = 0;
  payrollEmployees.forEach((employee) => {
    const employeeDays = Number(employee.days) || 0;
    days += employeeDays;
    gross += employeeDays * Number(employee.daily_rate);
    if (employeeDays > 0) active += 1;
  });

  document.getElementById('totalPayroll').textContent = ugx(gross);
  document.getElementById('totalDays').textContent = days;
  document.getElementById('unpaidBalance').textContent = ugx(gross);
  document.getElementById('employeeCountText').textContent = active + (active === 1 ? ' employee' : ' employees');
  document.getElementById('summaryEmployees').textContent = active;
  document.getElementById('summaryDays').textContent = days + (days === 1 ? ' day' : ' days');
  document.getElementById('summaryGross').textContent = ugx(gross);
  document.getElementById('netPay').textContent = ugx(gross);
}

function renderPayroll() {
  const list = document.getElementById('employeeList');
  if (!payrollEmployees.length) {
    list.innerHTML = '<div class="empty-state"><div><strong>No employees yet</strong><p>Add employees to start your payroll.</p></div></div>';
    updateTotals();
    refreshIcons();
    return;
  }

  list.innerHTML = payrollEmployees.map((employee) => `
    <article class="employee-card" data-id="${employee.id}">
      <div class="employee-row">
        <div class="employee-info"><div class="avatar">${employee.name.charAt(0).toUpperCase()}</div><div><p class="employee-name">${escapeHtml(employee.name)}</p><p class="employee-role">${escapeHtml(employee.role)}</p></div></div>
        <div class="pay-info"><strong class="employee-pay">${ugx(employee.days * employee.daily_rate)}</strong><span>${ugx(employee.daily_rate)} / day</span></div>
      </div>
      <div class="day-control"><label>Days worked</label><div class="stepper">
        <button class="minus-btn" aria-label="Remove a day from ${escapeHtml(employee.name)}"><i data-lucide="minus"></i></button>
        <input class="days-input" type="number" min="0" max="31" value="${employee.days}" aria-label="Days worked for ${escapeHtml(employee.name)}">
        <button class="plus-btn" aria-label="Add a day to ${escapeHtml(employee.name)}"><i data-lucide="plus"></i></button>
      </div></div>
    </article>`).join('');

  list.querySelectorAll('.employee-card').forEach((card) => {
    const employee = payrollEmployees.find((item) => item.id === Number(card.dataset.id));
    const input = card.querySelector('.days-input');
    const payText = card.querySelector('.employee-pay');

    card.querySelector('.minus-btn').addEventListener('click', () => {
      employee.days = Math.max(0, (Number(employee.days) || 0) - 1);
      input.value = employee.days;
      payText.textContent = ugx(employee.days * employee.daily_rate);
      updateTotals();
    });
    card.querySelector('.plus-btn').addEventListener('click', () => {
      employee.days = Math.min(31, (Number(employee.days) || 0) + 1);
      input.value = employee.days;
      payText.textContent = ugx(employee.days * employee.daily_rate);
      updateTotals();
    });
    input.addEventListener('input', () => {
      employee.days = Math.max(0, Math.min(31, Number(input.value) || 0));
      payText.textContent = ugx(employee.days * employee.daily_rate);
      updateTotals();
    });
  });

  updateTotals();
  refreshIcons();
}

async function loadPayroll() {
  const month = monthSelect.value;
  const data = await api('/api/payroll?month=' + encodeURIComponent(month));
  payrollEmployees = data.employees.map((employee) => ({ ...employee, days: Number(employee.days) }));
  document.getElementById('summaryMonth').textContent = month;
  document.getElementById('pageSubtitle').textContent = 'Enter each employee\'s days worked in ' + month + '.';
  const paid = payrollEmployees.length > 0 && payrollEmployees.every((employee) => employee.status === 'Paid');
  const badge = document.getElementById('statusBadge');
  badge.textContent = paid ? 'Paid' : 'Pending';
  badge.classList.toggle('paid', paid);
  renderPayroll();
}

async function savePayroll(status = 'Pending') {
  await api('/api/payroll', {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ month: monthSelect.value, status, entries: payrollEmployees.map((employee) => ({ employee_id: employee.id, days: employee.days })) })
  });
  await loadPayroll();
}

async function renderEmployees() {
  const employees = await api('/api/employees');
  const container = document.getElementById('employeesView');
  container.innerHTML = `<div class="management-table">
    <div class="management-row header"><span>Employee</span><span class="role-cell">Role</span><span>Daily rate</span><span></span></div>
    ${employees.length ? employees.map((employee) => `<div class="management-row"><div class="employee-cell"><div class="avatar">${employee.name.charAt(0).toUpperCase()}</div><strong>${escapeHtml(employee.name)}</strong></div><span class="role-cell">${escapeHtml(employee.role)}</span><strong>${ugx(employee.daily_rate)}</strong><button class="icon-btn danger delete-employee" data-id="${employee.id}" aria-label="Delete ${escapeHtml(employee.name)}"><i data-lucide="trash-2"></i></button></div>`).join('') : '<div class="management-row"><span>No employees added yet</span></div>'}
  </div>`;

  container.querySelectorAll('.delete-employee').forEach((button) => {
    button.addEventListener('click', async () => {
      if (!confirm('Delete this employee and all their payroll records?')) return;
      await api('/api/employees/' + button.dataset.id, { method: 'DELETE' });
      await renderEmployees();
      await loadPayroll();
      showToast('Employee deleted');
    });
  });
  refreshIcons();
}

async function renderHistory() {
  const records = await api('/api/history');
  const container = document.getElementById('historyView');
  container.innerHTML = `<div class="management-table"><div class="management-row header"><span>Month</span><span>Status</span><span>Gross pay</span><span>Employees</span></div>${records.length ? records.map((record) => `<div class="management-row"><strong>${escapeHtml(record.month)}</strong><span>${escapeHtml(record.status)}</span><strong>${ugx(record.gross_pay)}</strong><span>${record.employee_count}</span></div>`).join('') : '<div class="management-row"><span>No payroll history yet</span></div>'}</div>`;
}

function downloadCsv(filename, rows) {
  const csv = rows.map((row) => row.map((value) => '"' + String(value).replaceAll('"', '""') + '"').join(',')).join('\n');
  const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv' }));
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

async function exportPayroll() {
  const rows = [['Employee', 'Role', 'Days', 'Daily rate', 'Gross pay'], ...payrollEmployees.map((employee) => [employee.name, employee.role, employee.days, employee.daily_rate, employee.days * employee.daily_rate])];
  downloadCsv(monthSelect.value.replaceAll(' ', '-') + '-payroll.csv', rows);
}

async function exportHistory() {
  const records = await api('/api/history');
  downloadCsv('rewa-payroll-history.csv', [['Month', 'Status', 'Employees', 'Days', 'Gross pay'], ...records.map((record) => [record.month, record.status, record.employee_count, record.total_days, record.gross_pay])]);
}

function openEmployeeModal() {
  document.getElementById('employeeModal').classList.add('open');
  document.getElementById('employeeName').focus();
}

function closeEmployeeModal() {
  document.getElementById('employeeModal').classList.remove('open');
  document.getElementById('employeeForm').reset();
}

document.querySelectorAll('.tab').forEach((tab) => tab.addEventListener('click', async () => {
  activeView = tab.dataset.view;
  document.querySelectorAll('.tab').forEach((item) => item.classList.remove('active'));
  tab.classList.add('active');
  document.getElementById('pageTitle').textContent = activeView === 'payroll' ? 'Payroll' : activeView === 'employees' ? 'Employees' : 'History';
  document.getElementById('stats').hidden = activeView !== 'payroll';
  document.getElementById('payrollView').style.display = activeView === 'payroll' ? 'grid' : 'none';
  document.getElementById('bulkBar').style.display = activeView === 'payroll' ? 'flex' : 'none';
  document.getElementById('employeesView').classList.toggle('visible', activeView === 'employees');
  document.getElementById('historyView').classList.toggle('visible', activeView === 'history');

  const action = document.getElementById('headerAction');
  if (activeView === 'payroll') {
    action.innerHTML = '<i data-lucide="save"></i><span>Save payroll</span>';
    action.onclick = async () => { await savePayroll(); showToast('Payroll saved'); };
  } else if (activeView === 'employees') {
    action.innerHTML = '<i data-lucide="user-plus"></i><span>Add employee</span>';
    action.onclick = openEmployeeModal;
    await renderEmployees();
  } else {
    action.innerHTML = '<i data-lucide="download"></i><span>Export</span>';
    action.onclick = exportHistory;
    await renderHistory();
  }
  refreshIcons();
}));

monthSelect.addEventListener('change', loadPayroll);
document.getElementById('bulkButton').addEventListener('click', () => {
  payrollEmployees.forEach((employee) => { employee.days = 26; });
  renderPayroll();
});
document.getElementById('markPaid').addEventListener('click', async () => { await savePayroll('Paid'); showToast('Marked as paid'); });
document.getElementById('exportPayout').addEventListener('click', exportPayroll);
document.getElementById('closeModal').addEventListener('click', closeEmployeeModal);
document.getElementById('cancelModal').addEventListener('click', closeEmployeeModal);
document.getElementById('employeeModal').addEventListener('click', (event) => { if (event.target.id === 'employeeModal') closeEmployeeModal(); });

document.getElementById('employeeForm').addEventListener('submit', async (event) => {
  event.preventDefault();
  try {
    await api('/api/employees', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: document.getElementById('employeeName').value, role: document.getElementById('employeeRole').value, daily_rate: Number(document.getElementById('employeeRate').value) })
    });
    closeEmployeeModal();
    await renderEmployees();
    await loadPayroll();
    showToast('Employee added');
  } catch (error) {
    showToast(error.message);
  }
});

document.getElementById('headerAction').onclick = async () => { await savePayroll(); showToast('Payroll saved'); };
refreshIcons();
loadPayroll();
