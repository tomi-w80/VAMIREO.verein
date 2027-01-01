import { lazy, Suspense } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { useAuth } from "./auth/AuthContext";
import { Layout } from "./components/Layout";
import { Loading } from "./components/ui";
import { AccountPage } from "./pages/AccountPage";
import { HomePage } from "./pages/HomePage";
import { LoginPage, MfaSetupPage, MfaVerifyPage, PasswordChangePage } from "./pages/LoginPage";
import { AssociationPage } from "./pages/admin/AssociationPage";
import { AuditPage } from "./pages/admin/AuditPage";
import { LdapPage } from "./pages/admin/LdapPage";
import { MailLogPage } from "./pages/admin/MailLogPage";
import { OrganizationPage } from "./pages/admin/OrganizationPage";
import { PortalPage } from "./pages/admin/PortalPage";
import { NotificationsPage } from "./pages/NotificationsPage";
import { BillingPage } from "./pages/contributions/BillingPage";
import { BillingSettingsPage } from "./pages/contributions/BillingSettingsPage";
import { DonationsPage } from "./pages/contributions/DonationsPage";
import { DunningPage } from "./pages/contributions/DunningPage";
import { PrintListPage } from "./pages/contributions/PrintListPage";
import { RevenuesPage } from "./pages/contributions/RevenuesPage";
import { AccountTransactionsPage, AccountsPage } from "./pages/finance/AccountsPage";
import { DirectDebitBatchPage, DirectDebitsPage } from "./pages/finance/DirectDebitsPage";
import { BankingPage } from "./pages/finance/BankingPage";
import { BookingsPage } from "./pages/accounting/BookingsPage";
import { ClassificationPage } from "./pages/accounting/ClassificationPage";
import { PeriodsPage } from "./pages/accounting/PeriodsPage";
import { ReceiptsPage } from "./pages/accounting/ReceiptsPage";
import { FundingPage } from "./pages/accounting/FundingPage";
import { BudgetsPage } from "./pages/accounting/BudgetsPage";
import { MigrationPage, ReconciliationPage } from "./pages/migration/MigrationPage";
import { TaxExportPage } from "./pages/accounting/TaxExportPage";
import { DeletionListPage } from "./pages/privacy/DeletionListPage";
import { ReportsPage } from "./pages/accounting/ReportsPage";
import { ContributionStatusPage } from "./pages/finance/ContributionStatusPage";
import { CircularPage, CircularsPage } from "./pages/members/CircularsPage";
import { StatisticsPage } from "./pages/members/StatisticsPage";
import { MatchingPage } from "./pages/finance/MatchingPage";
import { StatementImportPage } from "./pages/finance/StatementImportPage";
import { ReceivablesPage } from "./pages/finance/ReceivablesPage";
import { ContributionsPage } from "./pages/contributions/ContributionsPage";
import { ApplicationPage, ApplicationsPage } from "./pages/members/ApplicationsPage";
import { ChangeRequestPage, ChangeRequestsPage } from "./pages/members/ChangeRequestsPage";
import { ImportBatchPage, ImportListPage } from "./pages/members/ImportPage";
import { MemberPage } from "./pages/members/MemberPage";
import { MemberFunctionsPage } from "./pages/members/MemberDetails";
import { HonorsPage, MemberGroupsPage } from "./pages/members/Relations";
import { MembersPage } from "./pages/members/MembersPage";
import { RolesPage } from "./pages/admin/RolesPage";
import { SettingsPage } from "./pages/admin/SettingsPage";
import { SystemPage } from "./pages/admin/SystemPage";
import { UserDetailPage } from "./pages/admin/UserDetailPage";
import { UsersPage } from "./pages/admin/UsersPage";
import { SmtpPage } from "./pages/admin/SmtpPage";
import { FintsPage } from "./pages/admin/FintsPage";
import { TemplatesPage } from "./pages/admin/TemplatesPage";

// Software-Info und Handbuch enthalten umfangreiche Texte und werden erst bei Bedarf geladen.
const SoftwareInfoPage = lazy(() => import("./pages/info/SoftwareInfoPage"));
const HandbookPage = lazy(() => import("./pages/info/HandbookPage"));

function Guard({ perm, children }: { perm: string; children: React.ReactElement }) {
  const { can } = useAuth();
  return can(perm) ? children : <Navigate to="/" replace />;
}

export function App() {
  const { me, loading } = useAuth();
  if (loading)
    return (
      <div className="auth-page">
        <Loading />
      </div>
    );
  if (!me) return <LoginPage />;
  if (me.session_stage === "password_change_required") return <PasswordChangePage />;
  if (me.session_stage === "mfa_setup_required") return <MfaSetupPage />;
  if (me.session_stage === "mfa_required") return <MfaVerifyPage />;
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<HomePage />} />
        <Route path="konto" element={<AccountPage />} />
        <Route path="benachrichtigungen" element={<NotificationsPage />} />
        <Route
          path="admin/software-info"
          element={
            <Suspense fallback={<Loading />}>
              <SoftwareInfoPage />
            </Suspense>
          }
        />
        <Route
          path="admin/handbuch/:book?"
          element={
            <Suspense fallback={<Loading />}>
              <HandbookPage />
            </Suspense>
          }
        />
        <Route
          path="mitglieder"
          element={
            <Guard perm="members.read">
              <MembersPage />
            </Guard>
          }
        />
        <Route
          path="mitglieder/neu"
          element={
            <Guard perm="members.write">
              <MemberPage />
            </Guard>
          }
        />
        <Route
          path="mitglieder/rundschreiben"
          element={
            <Guard perm="members.communicate">
              <CircularsPage />
            </Guard>
          }
        />
        <Route
          path="mitglieder/rundschreiben/:id"
          element={
            <Guard perm="members.communicate">
              <CircularPage />
            </Guard>
          }
        />
        <Route
          path="mitglieder/statistik"
          element={
            <Guard perm="members.read">
              <StatisticsPage />
            </Guard>
          }
        />
        <Route
          path="mitglieder/funktionen"
          element={
            <Guard perm="members.read">
              <MemberFunctionsPage />
            </Guard>
          }
        />
        <Route
          path="mitglieder/gruppen"
          element={
            <Guard perm="members.read">
              <MemberGroupsPage />
            </Guard>
          }
        />
        <Route
          path="mitglieder/ehrungen"
          element={
            <Guard perm="members.read">
              <HonorsPage />
            </Guard>
          }
        />
        <Route
          path="mitglieder/antraege"
          element={
            <Guard perm="portal.applications">
              <ApplicationsPage />
            </Guard>
          }
        />
        <Route
          path="mitglieder/antraege/:id"
          element={
            <Guard perm="portal.applications">
              <ApplicationPage />
            </Guard>
          }
        />
        <Route
          path="mitglieder/beitragsaenderungen"
          element={
            <Guard perm="portal.applications">
              <ChangeRequestsPage />
            </Guard>
          }
        />
        <Route
          path="mitglieder/beitragsaenderungen/:id"
          element={
            <Guard perm="portal.applications">
              <ChangeRequestPage />
            </Guard>
          }
        />
        <Route
          path="mitglieder/import"
          element={
            <Guard perm="members.import">
              <ImportListPage />
            </Guard>
          }
        />
        <Route
          path="mitglieder/import/:id"
          element={
            <Guard perm="members.import">
              <ImportBatchPage />
            </Guard>
          }
        />
        <Route
          path="mitglieder/:id"
          element={
            <Guard perm="members.read">
              <MemberPage />
            </Guard>
          }
        />
        <Route
          path="beitraege"
          element={
            <Guard perm="contributions.read">
              <ContributionsPage />
            </Guard>
          }
        />
        <Route
          path="abrechnung"
          element={
            <Guard perm="billing.prepare|billing.approve|invoices.cancel|invoices.send">
              <BillingPage />
            </Guard>
          }
        />
        <Route
          path="erloese"
          element={
            <Guard perm="revenues.write|billing.prepare|billing.approve">
              <RevenuesPage />
            </Guard>
          }
        />
        <Route
          path="abrechnung/druckliste"
          element={
            <Guard perm="invoices.send">
              <PrintListPage />
            </Guard>
          }
        />
        <Route
          path="abrechnung/mahnungen"
          element={
            <Guard perm="billing.prepare|billing.approve|invoices.send|billing.settings">
              <DunningPage />
            </Guard>
          }
        />
        <Route
          path="zuwendungen"
          element={
            <Guard perm="donations.manage|donations.confirm">
              <DonationsPage />
            </Guard>
          }
        />
        <Route
          path="abrechnung/einstellungen"
          element={
            <Guard perm="billing.settings">
              <BillingSettingsPage />
            </Guard>
          }
        />
        <Route
          path="finanzen/konten"
          element={
            <Guard perm="finance.read">
              <AccountsPage />
            </Guard>
          }
        />
        <Route
          path="finanzen/konten/:id"
          element={
            <Guard perm="finance.read">
              <AccountTransactionsPage />
            </Guard>
          }
        />
        <Route
          path="finanzen/importe/:id"
          element={
            <Guard perm="finance.read">
              <StatementImportPage />
            </Guard>
          }
        />
        <Route
          path="finanzen/lastschriften"
          element={
            <Guard perm="finance.read">
              <DirectDebitsPage />
            </Guard>
          }
        />
        <Route
          path="finanzen/lastschriften/:id"
          element={
            <Guard perm="finance.read">
              <DirectDebitBatchPage />
            </Guard>
          }
        />
        <Route
          path="finanzen/bankzugaenge"
          element={
            <Guard perm="finance.banking.use">
              <BankingPage />
            </Guard>
          }
        />
        <Route
          path="finanzen/buchungen"
          element={
            <Guard perm="accounting.read|accounting.write|accounting.master_data|accounting.finalize">
              <BookingsPage />
            </Guard>
          }
        />
        <Route
          path="finanzen/belege"
          element={
            <Guard perm="accounting.read|accounting.write|accounting.finalize|accounting.close|documents.write">
              <ReceiptsPage />
            </Guard>
          }
        />
        <Route
          path="finanzen/auswertungen"
          element={
            <Guard perm="accounting.read|accounting.write|accounting.finalize|accounting.close|accounting.export">
              <ReportsPage />
            </Guard>
          }
        />
        <Route
          path="finanzen/beitrags-soll-ist"
          element={
            <Guard perm="receivables.read|receivables.manage|accounting.read|accounting.export">
              <ContributionStatusPage />
            </Guard>
          }
        />
        <Route
          path="datenschutz/loeschliste"
          element={
            <Guard perm="privacy.deletions">
              <DeletionListPage />
            </Guard>
          }
        />
        <Route
          path="finanzen/foerderprojekte"
          element={
            <Guard perm="accounting.read|accounting.write|accounting.finalize|accounting.close|accounting.export|accounting.master_data">
              <FundingPage />
            </Guard>
          }
        />
        <Route
          path="finanzen/budgets"
          element={
            <Guard perm="accounting.read|accounting.write|accounting.master_data|accounting.finalize|accounting.close|accounting.export">
              <BudgetsPage />
            </Guard>
          }
        />
        <Route
          path="finanzen/steuerberatung"
          element={
            <Guard perm="accounting.read|accounting.write|accounting.master_data|accounting.finalize|accounting.close|accounting.export">
              <TaxExportPage />
            </Guard>
          }
        />
        <Route
          path="datenuebernahme"
          element={
            <Guard perm="migration.reconcile">
              <MigrationPage />
            </Guard>
          }
        />
        <Route
          path="datenuebernahme/:id"
          element={
            <Guard perm="migration.reconcile">
              <ReconciliationPage />
            </Guard>
          }
        />
        <Route
          path="finanzen/klassifikation"
          element={
            <Guard perm="accounting.read|accounting.write|accounting.master_data">
              <ClassificationPage />
            </Guard>
          }
        />
        <Route
          path="finanzen/abschluss"
          element={
            <Guard perm="accounting.read|accounting.finalize|accounting.close|accounting.reopen|accounting.settings">
              <PeriodsPage />
            </Guard>
          }
        />
        <Route
          path="finanzen/zuordnung"
          element={
            <Guard perm="receivables.manage">
              <MatchingPage />
            </Guard>
          }
        />
        <Route
          path="finanzen/offene-posten"
          element={
            <Guard perm="receivables.read|receivables.manage">
              <ReceivablesPage />
            </Guard>
          }
        />
        <Route
          path="admin/verein"
          element={
            <Guard perm="system.association.read|system.association.manage">
              <AssociationPage />
            </Guard>
          }
        />
        <Route
          path="admin/portal"
          element={
            <Guard perm="system.portal.read|system.portal.manage">
              <PortalPage />
            </Guard>
          }
        />
        <Route
          path="admin/benutzer"
          element={
            <Guard perm="system.users.read|system.users.manage">
              <UsersPage />
            </Guard>
          }
        />
        <Route
          path="admin/benutzer/:id"
          element={
            <Guard perm="system.users.read|system.users.manage">
              <UserDetailPage />
            </Guard>
          }
        />
        <Route
          path="admin/rollen"
          element={
            <Guard perm="system.roles.read|system.roles.manage">
              <RolesPage />
            </Guard>
          }
        />
        <Route
          path="admin/organisation"
          element={
            <Guard perm="system.org.read|system.org.manage">
              <OrganizationPage />
            </Guard>
          }
        />
        <Route
          path="admin/ldap"
          element={
            <Guard perm="system.ldap.read|system.ldap.manage">
              <LdapPage />
            </Guard>
          }
        />
        <Route
          path="admin/einstellungen"
          element={
            <Guard perm="system.settings.read|system.settings.manage">
              <SettingsPage />
            </Guard>
          }
        />
        <Route
          path="admin/protokoll"
          element={
            <Guard perm="audit.read">
              <AuditPage />
            </Guard>
          }
        />
        <Route
          path="admin/system"
          element={
            <Guard perm="system.info.read">
              <SystemPage />
            </Guard>
          }
        />
        <Route
          path="admin/e-mail"
          element={
            <Guard perm="system.smtp.read|system.smtp.manage">
              <SmtpPage />
            </Guard>
          }
        />
        <Route
          path="admin/bankanbindung"
          element={
            <Guard perm="system.settings.read|system.settings.manage">
              <FintsPage />
            </Guard>
          }
        />
        <Route
          path="admin/e-mail/protokoll"
          element={
            <Guard perm="system.smtp.read|system.smtp.manage">
              <MailLogPage />
            </Guard>
          }
        />
        <Route
          path="admin/vorlagen"
          element={
            <Guard perm="config.templates.read|config.templates.manage">
              <TemplatesPage />
            </Guard>
          }
        />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}
