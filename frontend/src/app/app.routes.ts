import { Routes } from '@angular/router';
import { UrlFormComponent } from './components/url-form/url-form.component';
import { ExpiredComponent } from './components/expired/expired.component';
import { LinkStatsComponent } from './components/link-stats/link-stats.component';

export const routes: Routes = [
    { path: '', component: UrlFormComponent },
    { path: 'expired', component: ExpiredComponent },
    { path: 'stats/:code', component: LinkStatsComponent },
    { path: '**', redirectTo: '/' }
];
