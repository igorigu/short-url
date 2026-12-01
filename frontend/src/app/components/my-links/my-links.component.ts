import { Component, computed, inject } from '@angular/core';
import { RouterLink } from '@angular/router';
import { LinkHistoryService } from '../../services/link-history.service';
import { CopyBtnComponent } from '../copy-btn/copy-btn.component';
import { IconComponent } from '../icon/icon.component';
import { formatApiDate, parseApiDate, relativeTime } from '../../utils/dates';
import { avatarColors, domainOf, withoutProtocol } from '../../utils/urls';

@Component({
  selector: 'app-my-links',
  imports: [RouterLink, CopyBtnComponent, IconComponent],
  templateUrl: './my-links.component.html',
  styleUrl: './my-links.component.scss'
})
export class MyLinksComponent {
  readonly history = inject(LinkHistoryService);

  readonly items = computed(() => {
    const now = Date.now();
    return this.history.links().map(link => {
      const expires = parseApiDate(link.expiresAt);
      const domain = domainOf(link.originalUrl);
      return {
        ...link,
        domain,
        initial: (domain[0] ?? '?').toUpperCase(),
        colors: avatarColors(domain),
        display: withoutProtocol(link.shortUrl),
        expired: expires !== null && expires.getTime() < now,
        expiresLabel: relativeTime(expires, now),
        expiresExact: formatApiDate(link.expiresAt),
      };
    });
  });

  remove(shortCode: string): void {
    this.history.remove(shortCode);
  }
}
